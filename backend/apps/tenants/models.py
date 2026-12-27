from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.audit.decorators import audited
from apps.core.models import TimeStampedModel

INVITATION_LIFETIME = timedelta(days=7)


class Role(models.TextChoices):
    OWNER = "owner", "Sahip"
    ADMIN = "admin", "Yönetici"
    MEMBER = "member", "Üye"


@audited
class Organization(TimeStampedModel):
    """Müşterin olan işletme. Veriler birbirinden bu sınırla ayrılır."""

    name = models.CharField("organizasyon adı", max_length=100)
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="Membership",
        related_name="organizations",
        verbose_name="üyeler",
    )

    class Meta:
        verbose_name = "organizasyon"
        verbose_name_plural = "organizasyonlar"
        ordering = ["name", "pk"]

    def __str__(self):
        return self.name


@audited
class Membership(models.Model):
    """Kim, hangi organizasyonda, hangi rolde."""

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name="organizasyon",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="memberships",
        verbose_name="kullanıcı",
    )
    role = models.CharField(
        "rol", max_length=10, choices=Role.choices, default=Role.MEMBER
    )
    created_at = models.DateTimeField("katılma", auto_now_add=True)
    # Yeniden girişte en son seçilen organizasyon açılır
    selected_at = models.DateTimeField("son seçilme", null=True, editable=False)

    class Meta:
        verbose_name = "üyelik"
        verbose_name_plural = "üyelikler"
        ordering = ["created_at", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "user"], name="unique_membership"
            )
        ]

    def __str__(self):
        return f"{self.user} ({self.organization})"

    @property
    def assignable_roles(self):
        """Davet ederken verebileceği ve yönetebileceği roller."""
        if self.role == Role.OWNER:
            return [Role.MEMBER, Role.ADMIN, Role.OWNER]
        if self.role == Role.ADMIN:
            return [Role.MEMBER]
        return []

    def can_manage(self, member):
        return (
            member.organization_id == self.organization_id
            and member.role in self.assignable_roles
        )


@audited
class Invitation(models.Model):
    """Bekleyen davet. Kabul edilince silinir."""

    organization = models.ForeignKey(
        Organization,
        on_delete=models.CASCADE,
        related_name="invitations",
        verbose_name="organizasyon",
    )
    email = models.EmailField("e-posta")
    role = models.CharField(
        "rol", max_length=10, choices=Role.choices, default=Role.MEMBER
    )
    sent_at = models.DateTimeField("gönderilme", default=timezone.now)

    class Meta:
        verbose_name = "davet"
        verbose_name_plural = "davetler"
        ordering = ["-sent_at", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "email"], name="unique_invitation"
            )
        ]

    def __str__(self):
        return f"{self.email} ({self.organization})"

    @property
    def is_expired(self):
        return self.sent_at < timezone.now() - INVITATION_LIFETIME
