from django.db import models


class Action(models.TextChoices):
    CREATE = "create", "Ekleme"
    UPDATE = "update", "Değiştirme"
    DELETE = "delete", "Silme"


class AuditEntry(models.Model):
    """Kim, ne zaman, hangi organizasyonda, neyi değiştirdi. `@audited` yazar.

    Bilerek ForeignKey yoktur: kişi, organizasyon ya da kayıt silinince geçmiş
    silinmez, adlar o günkü haliyle okunur.
    """

    created_at = models.DateTimeField("zaman", auto_now_add=True)
    actor_id = models.CharField("kişi no", max_length=64, blank=True)
    actor_name = models.CharField("kişi", max_length=255)
    organization_id = models.CharField("organizasyon no", max_length=64, blank=True)
    organization_name = models.CharField("organizasyon", max_length=255, blank=True)
    action = models.CharField("işlem", max_length=10, choices=Action.choices)
    model = models.CharField("tablo", max_length=255)
    model_name = models.CharField("tür", max_length=255)
    object_id = models.CharField("kayıt no", max_length=255)
    object_name = models.CharField("kayıt", max_length=255)
    # [{"field": "role", "label": "rol", "old": "Üye", "new": "Yönetici"}]
    changes = models.JSONField("değişiklikler", default=list)

    class Meta:
        verbose_name = "denetim kaydı"
        verbose_name_plural = "denetim kayıtları"
        ordering = ["-pk"]

    def __str__(self):
        return f"{self.get_action_display()}: {self.object_name}"
