import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("notes", "0001_initial"),
        ("tenants", "0002_existing_users"),
    ]

    operations = [
        migrations.AddField(
            model_name="note",
            name="organization",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.CASCADE, to="tenants.organization", verbose_name="organizasyon"),
        ),
    ]
