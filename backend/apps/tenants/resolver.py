"""Hangi organizasyon? Bu sorunun kodda tek cevap yeri burasıdır.

Seçim her istekte üyelikle doğrulanır. İleride berber.site.com gibi adresler istersen
burası değişir: organizasyonu session yerine adresten bul, üyeliği yine kontrol et.
"""

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured, PermissionDenied
from django.db.models import F
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from .models import Membership, Organization, Role

SESSION_KEY = "organization_id"
API_HEADER = "X-Organization"


def get_web_membership(request):
    """Seçili organizasyondaki üyelik. Kişinin hiç organizasyonu yoksa None."""
    if not settings.MULTI_TENANT:
        return _get_single_membership(request.user)

    memberships = request.user.memberships.select_related("organization")
    selected_id = request.session.get(SESSION_KEY)
    membership = memberships.filter(organization=selected_id).first()
    if membership is None:  # yeni giriş ya da üyelikten çıkarılmış
        membership = memberships.order_by(
            F("selected_at").desc(nulls_last=True), "pk"
        ).first()
        if membership:
            request.session[SESSION_KEY] = membership.organization_id
    return membership


def select_organization(request, organization_id):
    """Seçimi hatırlar. Kişi üye değilse False döndürür."""
    updated = request.user.memberships.filter(organization=organization_id).update(
        selected_at=timezone.now()
    )
    if updated:
        request.session[SESSION_KEY] = organization_id
    return bool(updated)


def get_api_membership(request):
    """API seçim hatırlamaz, organizasyonu her istekte X-Organization başlığı söyler."""
    if not settings.MULTI_TENANT:
        return _get_single_membership(request.user)

    memberships = list(request.user.memberships.select_related("organization"))
    header = request.headers.get(API_HEADER)
    if header is None:
        if len(memberships) > 1:
            raise ValidationError({"detail": f"{API_HEADER} başlığı gerekli."})
        if memberships:
            return memberships[0]
    for membership in memberships:
        if str(membership.organization_id) == header:
            return membership
    raise PermissionDenied


def _get_single_membership(user):
    organization = _get_single_organization()
    membership, _ = Membership.objects.get_or_create(
        organization=organization,
        user=user,
        defaults={"role": Role.OWNER if user.is_superuser else Role.MEMBER},
    )
    membership.organization = organization
    return membership


def _get_single_organization():
    organizations = Organization.objects.order_by("pk")[:2]
    if len(organizations) > 1:
        # Rastgele birini seçmek herkesi başkasının verisine sokardı
        raise ImproperlyConfigured(
            "MULTI_TENANT=False ama birden fazla organizasyon var. MULTI_TENANT=True yap "
            "ya da yönetim panelinde tek organizasyon bırak."
        )
    if organizations:
        return organizations[0]
    return Organization.objects.create(name=settings.SITE_NAME[:100])
