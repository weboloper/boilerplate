from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.core import signing
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse

from apps.core.jobs import app

SIGNUP_SALT = "accounts.signup"


@app.task
def send_password_reset_email(email, domain, use_https):
    """Hesap varsa sıfırlama linkini yollar, yoksa bir şey yapmaz.

    Link burada üretilir, böylece iş kuyruğuna ve loglara yazılmaz.
    """
    form = PasswordResetForm({"email": email})
    if form.is_valid():
        form.save(
            domain_override=domain,
            use_https=use_https,
            subject_template_name="accounts/emails/password_reset_subject.txt",
            email_template_name="accounts/emails/password_reset.txt",
            extra_email_context={"site_name": settings.SITE_NAME},
        )


@app.task(retry=3)
def send_signup_email(email, domain, use_https):
    """Kayıt linkini yollar. Hesap zaten varsa bunu yalnızca e-postanın sahibine söyler."""
    has_account = get_user_model().objects.filter(email=email).exists()
    if has_account:
        subject, template = "hesabın zaten var", "signup_existing.txt"
        path = reverse("login")
    else:
        subject, template = "kaydını tamamla", "signup.txt"
        path = reverse("signup_confirm", args=[signing.dumps(email, salt=SIGNUP_SALT)])
    context = {
        "site_name": settings.SITE_NAME,
        "url": f"{'https' if use_https else 'http'}://{domain}{path}",
    }
    body = render_to_string(f"accounts/emails/{template}", context)
    send_mail(f"{settings.SITE_NAME}: {subject}", body, None, [email])
