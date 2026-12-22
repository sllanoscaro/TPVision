"""Proceso de envío de WhatsApp: corre como el servicio `worker` de Docker Compose."""

import logging
import signal
import time

from django.core.management.base import BaseCommand
from django.db import close_old_connections

from whatsapp import sending

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Envía los mensajes de WhatsApp pendientes y reintenta los que fallaron por errores transitorios."

    def add_arguments(self, parser):
        parser.add_argument("--interval", type=float, default=5.0, help="Segundos de espera sin mensajes listos.")
        parser.add_argument("--once", action="store_true", help="Una sola vuelta (para pruebas).")

    def handle(self, *args, interval: float, once: bool, **options):
        self.stopping = False
        signal.signal(signal.SIGTERM, self._stop)
        signal.signal(signal.SIGINT, self._stop)

        sending.recover_interrupted()
        self.stdout.write(f"WhatsApp: worker iniciado (emisor {sending.get_sender().__class__.__name__}).")
        while not self.stopping:
            try:
                taken = sending.run_once()
            except Exception:
                logger.exception("WhatsApp: error en el worker; se reintenta en la próxima vuelta")
                taken = 0
            if once:
                break
            if not taken:
                self._sleep(interval)
            # Entre vueltas: descarta conexiones caídas (p. ej. si se reinició la base).
            close_old_connections()
        self.stdout.write("WhatsApp: worker detenido.")

    def _stop(self, *args):
        self.stopping = True

    def _sleep(self, seconds: float):
        # En pasos cortos, para detenerse rápido con SIGTERM.
        deadline = time.monotonic() + seconds
        while not self.stopping and time.monotonic() < deadline:
            time.sleep(min(0.5, deadline - time.monotonic()))
