"""Web sayfalarının ve API'nin ortak kullandığı hesap işlemleri."""

import hashlib
import secrets
from datetime import timedelta

from axes.helpers import get_client_ip_address
from axes.utils import reset as reset_lockout
from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import signing
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.utils.http import urlsafe_base64_decode

from .models import ApiToken, EmailRequest
from .tasks import SIGNUP_SALT, send_password_reset_email, send_signup_email

API_TOKEN_LIFETIME = timedelta(days=90)
SIGNUP_LINK_LIFETIME = timedelta(days=1)

# Bir saat içinde gönderilebilecek kayıt ve sıfırlama e-postaları
EMAIL_REQUEST_WINDOW = timedelta(hours=1)
MAX_REQUESTS_PER_EMAIL = 5
MAX_REQUESTS_PER_IP = 20
TOO_MANY_REQUESTS = "Çok fazla istek gönderildi. Bir saat sonra yeniden dene."


def request_signup(request, email):
    """Kayıt linki yollar. İstek sınırı aşıldıysa False döndürür."""
    return _defer_email(send_signup_email, request, email)


def get_signup_email(token):
    """Kayıt linki geçerliyse doğrulanmış e-postayı, değilse None döndürür."""
    try:
        return signing.loads(token, salt=SIGNUP_SALT, max_age=SIGNUP_LINK_LIFETIME)
    except signing.BadSignature:
        return None


def create_account(email, password=None, **fields):
    """E-postası doğrulanmış kişiye hesap açar, hesap zaten varsa None döndürür.

    Google ile giriş gibi yollar da bunu kullanır, onlarda şifre verilmez.
    """
    try:
        with transaction.atomic():
            return get_user_model().objects.create_user(email, password, **fields)
    except IntegrityError:
        return None


def request_password_reset(request, email):
    """Sıfırlama linki yollar. İstek sınırı aşıldıysa False döndürür."""
    return _defer_email(send_password_reset_email, request, email)


def _defer_email(task, request, email):
    # Hesap olsa da olmasa da aynı iş çağrılır, cevap kayıtlı e-postaları belli etmez
    email = get_user_model().objects.normalize_email(email)
    ip_address = get_client_ip_address(request)
    window_start = timezone.now() - EMAIL_REQUEST_WINDOW
    EmailRequest.objects.filter(created_at__lt=window_start).delete()
    if (
        EmailRequest.objects.filter(email=email).count() >= MAX_REQUESTS_PER_EMAIL
        or EmailRequest.objects.filter(ip_address=ip_address).count()
        >= MAX_REQUESTS_PER_IP
    ):
        return False
    EmailRequest.objects.create(email=email, ip_address=ip_address)
    task.defer(email=email, domain=request.get_host(), use_https=request.is_secure())
    return True


def get_user_from_reset_link(uid, token):
    """Sıfırlama linkindeki bilgiler geçerliyse kullanıcıyı, değilse None döndürür."""
    User = get_user_model()
    try:
        user = User.objects.get(pk=urlsafe_base64_decode(uid).decode(), is_active=True)
    except ValueError, OverflowError, User.DoesNotExist:
        return None
    return user if default_token_generator.check_token(user, token) else None


def set_password(user, password):
    user.set_password(password)
    user.save(update_fields=["password"])
    user.api_tokens.all().delete()


def unlock_login(user):
    reset_lockout(username=user.email)


def create_api_token(user):
    """Token'ı döndürür. Veritabanında özeti kaldığı için bir daha gösterilemez."""
    user.api_tokens.filter(expires_at__lte=timezone.now()).delete()
    key = secrets.token_urlsafe(32)
    ApiToken.objects.create(
        user=user,
        key_hash=_hash(key),
        session_hash=user.get_session_auth_hash(),
        expires_at=timezone.now() + API_TOKEN_LIFETIME,
    )
    return key


def get_api_token(key):
    """Geçerli token kaydını, yoksa None döndürür."""
    token = (
        ApiToken.objects.select_related("user")
        .filter(
            key_hash=_hash(key), expires_at__gt=timezone.now(), user__is_active=True
        )
        .first()
    )
    if token and constant_time_compare(
        token.session_hash, token.user.get_session_auth_hash()
    ):
        return token
    return None


def _hash(key):
    return hashlib.sha256(key.encode()).hexdigest()
