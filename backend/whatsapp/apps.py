from django.apps import AppConfig


class WhatsappConfig(AppConfig):
    name = "whatsapp"
    verbose_name = "WhatsApp"

    def ready(self):
        # Conecta el receptor de los eventos de cambio de estado del pedido.
        from . import receivers  # noqa: F401
