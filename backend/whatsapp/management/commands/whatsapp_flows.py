"""Escribe en `whatsapp/flows/` los dos formularios de pedido, para pegarlos en el
Builder de Meta (ver README, "Pedidos por WhatsApp")."""

from django.core.management.base import BaseCommand

from whatsapp import order_flows


class Command(BaseCommand):
    help = "Genera el JSON de los formularios de pedido de WhatsApp Flows."

    def handle(self, *args, **options):
        order_flows.FLOWS_DIR.mkdir(exist_ok=True)
        for path, content in order_flows.files().items():
            path.write_text(content, encoding="utf-8", newline="\n")
            self.stdout.write(f"{path.relative_to(order_flows.FLOWS_DIR.parent.parent)}")
