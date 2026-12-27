from django.db import models


class TimeStampedModel(models.Model):
    """Oluşturulma ve güncellenme zamanı tutan modeller bundan türer."""

    created_at = models.DateTimeField("oluşturulma", auto_now_add=True)
    updated_at = models.DateTimeField("güncellenme", auto_now=True)

    class Meta:
        abstract = True
