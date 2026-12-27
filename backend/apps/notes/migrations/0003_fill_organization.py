"""Eski notları, sahiplerinin organizasyonuna bağlar."""

from django.db import migrations
from django.db.models import OuterRef, Subquery


def fill_organization(apps, schema_editor):
    Note = apps.get_model("notes", "Note")
    Membership = apps.get_model("tenants", "Membership")
    first = Membership.objects.filter(user=OuterRef("owner")).order_by("pk")
    Note.objects.filter(organization=None).update(
        organization=Subquery(first.values("organization")[:1])
    )


class Migration(migrations.Migration):

    dependencies = [
        ("notes", "0002_note_organization"),
    ]

    operations = [migrations.RunPython(fill_organization, migrations.RunPython.noop)]
