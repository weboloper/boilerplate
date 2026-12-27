from django.conf import settings
from django.core import signing
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse

from apps.core.jobs import app

from .models import INVITATION_LIFETIME, Invitation

INVITATION_SALT = "tenants.invitation"


@app.task(retry=3)
def send_invitation_email(invitation_id, domain, use_https):
    """Davet linkini yollar. Link burada üretilir, kuyruğa ve loglara yazılmaz."""
    invitation = (
        Invitation.objects.select_related("organization")
        .filter(pk=invitation_id)
        .first()
    )
    if invitation is None:  # iş beklerken iptal edildi
        return
    token = signing.dumps(invitation.pk, salt=INVITATION_SALT)
    path = reverse("tenants:invitation", args=[token])
    context = {
        "site_name": settings.SITE_NAME,
        "organization": invitation.organization,
        "url": f"{'https' if use_https else 'http'}://{domain}{path}",
        "days": INVITATION_LIFETIME.days,
    }
    body = render_to_string("tenants/emails/invitation.txt", context)
    send_mail(f"{settings.SITE_NAME}: davetin var", body, None, [invitation.email])
