from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.audit.decorators import audited

from .managers import UserManager


@audited(deletes_only=True)
class User(AbstractUser):
    username = None
    email = models.EmailField(_("email address"), unique=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    def save(self, *args, **kwargs):
        # Ali@x.com ile ali@x.com aynı hesap sayılsın
        self.email = type(self).objects.normalize_email(self.email)
        super().save(*args, **kwargs)


class ApiToken(models.Model):
    """Mobil uygulamanın oturumu. Token'ın kendisi değil, yalnızca özeti saklanır."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="api_tokens"
    )
    key_hash = models.CharField(max_length=64, unique=True)
    # Şifre değişince bu değer tutmaz ve token geçersiz olur
    session_hash = models.CharField(max_length=128)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    def __str__(self):
        return f"{self.user} ({self.created_at:%Y-%m-%d})"


class EmailRequest(models.Model):
    """Şifre sıfırlama ve kayıt e-postası istekleri, yalnızca sınırı saymak için."""

    email = models.EmailField()
    ip_address = models.GenericIPAddressField(null=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    def __str__(self):
        return self.email
