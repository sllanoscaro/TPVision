from django.apps import AppConfig


class DispatchConfig(AppConfig):
    name = "dispatch"

    def ready(self):
        # Conecta los receptores de la señal orders.signals.order_changed.
        from . import receivers  # noqa: F401
