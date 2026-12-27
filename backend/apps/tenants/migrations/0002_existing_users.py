"""Bu app eklenmeden önce kayıtlı kullanıcıları organizasyonlara yerleştirir."""

from django.conf import settings
from django.db import migrations


def add_memberships(apps, schema_editor):
    Organization = apps.get_model("tenants", "Organization")
    Membership = apps.get_model("tenants", "Membership")
    User = apps.get_model(settings.AUTH_USER_MODEL)
    users = User.objects.filter(memberships=None).order_by("pk")

    if settings.MULTI_TENANT:
        # Kimse başkasının verisini görmesin diye herkese ayrı organizasyon
        for user in users:
            name = f"{user.first_name} {user.last_name}".strip()
            organization = Organization.objects.create(
                name=(name or user.email.partition("@")[0])[:100]
            )
            Membership.objects.create(
                organization=organization, user=user, role="owner"
            )
        return

    organization = Organization.objects.first() or Organization.objects.create(
        name=settings.SITE_NAME[:100]
    )
    for user in users:
        Membership.objects.create(
            organization=organization,
            user=user,
            role="owner" if user.is_superuser else "member",
        )


class Migration(migrations.Migration):

    dependencies = [
        ("tenants", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("accounts", "0003_emailrequest"),
    ]

    operations = [migrations.RunPython(add_memberships, migrations.RunPython.noop)]
