"""Organizasyon, üyelik ve davet işlemleri."""

from django.contrib.auth import get_user_model
from django.core import signing
from django.db import transaction
from django.utils import timezone

from apps.accounts.email_limit import allow_email_request

from .models import Invitation, Membership, Organization, Role
from .tasks import INVITATION_SALT, send_invitation_email


class LastOwnerError(Exception):
    """Organizasyon sahipsiz kalamaz."""


@transaction.atomic
def create_organization(user, name=""):
    """Organizasyonu açar, kişiyi sahibi yapar. Ad boşsa kişinin adı kullanılır."""
    name = name or user.get_full_name() or user.email.partition("@")[0]
    organization = Organization.objects.create(name=" ".join(name.split())[:100])
    Membership.objects.create(organization=organization, user=user, role=Role.OWNER)
    return organization


def invite(request, email, role):
    """Davet linki yollar, bekleyen davet varsa yeniler. Sınır aşıldıysa False döner.

    E-postanın sitede hesabı olup olmadığına bakmaz, davet eden bunu öğrenemez.
    """
    email = get_user_model().objects.normalize_email(email)
    if not allow_email_request(request, email):
        return False
    invitation, _ = Invitation.objects.update_or_create(
        organization=request.membership.organization,
        email=email,
        defaults={"role": role, "sent_at": timezone.now()},
    )
    send_invitation_email.defer(
        invitation_id=invitation.pk,
        domain=request.get_host(),
        use_https=request.is_secure(),
    )
    return True


def get_invitation(token):
    """Linkteki davet hâlâ geçerliyse daveti, değilse None döndürür."""
    try:
        invitation_id = signing.loads(token, salt=INVITATION_SALT)
    except signing.BadSignature:
        return None
    invitation = (
        Invitation.objects.select_related("organization")
        .filter(pk=invitation_id)
        .first()
    )
    return None if invitation is None or invitation.is_expired else invitation


@transaction.atomic
def accept_invitation(invitation, user):
    """Kişiyi üye yapar. Davet bu arada kullanıldı ya da iptal edildiyse False döner."""
    # Kilit, aynı davetin iki kez kullanılmasını önler
    locked = Invitation.objects.select_for_update().filter(pk=invitation.pk).first()
    if locked is None or not locked.delete()[0]:
        return False
    # Zaten üyeyse rolü değişmez
    Membership.objects.get_or_create(
        organization=invitation.organization,
        user=user,
        defaults={"role": invitation.role},
    )
    return True


@transaction.atomic
def change_role(member, role):
    if role != Role.OWNER:
        _require_another_owner(member)
    # update() yerine save(): toplu işlemler denetim kaydına yazılmaz
    member = Membership.objects.select_for_update().filter(pk=member.pk).first()
    if member:
        member.role = role
        member.save(update_fields=["role"])


@transaction.atomic
def remove_member(member):
    _require_another_owner(member)
    member.delete()


def _require_another_owner(member):
    """Kişi tek sahipse hata verir."""
    # Kilit, iki sahibin aynı anda birbirini çıkarmasını önler
    Organization.objects.select_for_update().get(pk=member.organization_id)
    owners = Membership.objects.filter(
        organization=member.organization_id, role=Role.OWNER
    )
    if list(owners.values_list("pk", flat=True)) == [member.pk]:
        raise LastOwnerError
