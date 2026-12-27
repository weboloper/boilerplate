"""Kayıt, şifre sıfırlama ve davet e-postalarının ortak sınırı."""

from datetime import timedelta

from axes.helpers import get_client_ip_address
from django.utils import timezone

from .models import EmailRequest

EMAIL_REQUEST_WINDOW = timedelta(hours=1)
MAX_REQUESTS_PER_EMAIL = 5
MAX_REQUESTS_PER_IP = 20
TOO_MANY_REQUESTS = "Çok fazla istek gönderildi. Bir saat sonra yeniden dene."


def allow_email_request(request, email):
    """İsteği sayar. Son bir saatteki sınır aşıldıysa False döndürür."""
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
    return True
