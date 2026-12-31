import django.db.models.deletion
from django.db import migrations, models


def delete_forms(apps, schema_editor):
    """Los formularios de Meta que hubiera no sirven en la página web y no tienen
    vencimiento. Solo existieron en equipos de desarrollo."""
    apps.get_model("whatsapp", "OrderForm").objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("orders", "0005_customer_acceptance"),
        ("whatsapp", "0003_order_forms"),
    ]

    operations = [
        migrations.RunPython(delete_forms, migrations.RunPython.noop, elidable=True),
        migrations.RemoveField(model_name="orderform", name="products"),
        migrations.RemoveField(model_name="orderform", name="inbound"),
        migrations.RemoveField(model_name="inboundmessage", name="data"),
        migrations.AddField(
            model_name="orderform",
            name="expires_at",
            field=models.DateTimeField(default=None),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name="orderform",
            name="data",
            field=models.JSONField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="orderform",
            name="result",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="+",
                to="orders.order",
            ),
        ),
        migrations.AddIndex(
            model_name="orderform",
            index=models.Index(fields=["phone"], name="order_form_phone_idx"),
        ),
    ]
