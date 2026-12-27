import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("notes", "0003_fill_organization"),
    ]

    operations = [
        migrations.AlterField(
            model_name="note",
            name="organization",
            field=models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="tenants.organization", verbose_name="organizasyon"),
        ),
    ]
