from django.db import migrations


def create_row(apps, schema_editor):
    """Crea la fila única de configuración con un cargo por despacho de $0."""
    DeliverySettings = apps.get_model("orders", "DeliverySettings")
    DeliverySettings.objects.get_or_create(pk=1, defaults={"delivery_fee": 0})


class Migration(migrations.Migration):
    dependencies = [
        ("orders", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_row, migrations.RunPython.noop),
    ]
