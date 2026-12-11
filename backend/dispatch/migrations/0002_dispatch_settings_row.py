from django.db import migrations


def create_row(apps, schema_editor):
    """Crea la fila única de configuración, sin origen ni precio del diésel."""
    DispatchSettings = apps.get_model("dispatch", "DispatchSettings")
    DispatchSettings.objects.get_or_create(pk=1)


class Migration(migrations.Migration):
    dependencies = [
        ("dispatch", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_row, migrations.RunPython.noop),
    ]
