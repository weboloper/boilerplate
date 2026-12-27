from django.conf import settings
from django.db import models

from apps.audit.decorators import audited
from apps.tenants.base import TenantModel


@audited(deletes_only=True)
class Note(TenantModel):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notes",
        verbose_name="sahibi",
    )
    title = models.CharField("başlık", max_length=200)
    body = models.TextField("içerik", blank=True)

    class Meta:
        verbose_name = "not"
        verbose_name_plural = "notlar"
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.title
