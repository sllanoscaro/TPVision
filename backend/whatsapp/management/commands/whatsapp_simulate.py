"""Simula eventos de Meta contra el webhook local, firmados con
WHATSAPP_APP_SECRET, para probar sin Meta (ver README, "Avisos por WhatsApp").

  python manage.py whatsapp_simulate status <wamid|#pedido> delivered|read|failed
  python manage.py whatsapp_simulate message <celular> "<texto>"

`#<pedido>` toma el último aviso enviado de ese pedido.
"""

import json
import time
import urllib.error
import urllib.request
import uuid

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from customers.normalization import InvalidMobileError, normalize_cl_mobile
from whatsapp.models import OutgoingMessage
from whatsapp.views import signature_for

DEFAULT_URL = "http://localhost:8000/webhooks/whatsapp/"
FAILED_CODE = 131026  # El celular no puede recibir mensajes de WhatsApp.


def envelope(value: dict) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": settings.WHATSAPP_BUSINESS_ACCOUNT_ID or "simulado",
                "changes": [{"field": "messages", "value": {"messaging_product": "whatsapp", **value}}],
            }
        ],
    }


class Command(BaseCommand):
    help = "Envía al webhook local un evento de WhatsApp simulado y firmado."

    def add_arguments(self, parser):
        parser.add_argument("--url", default=DEFAULT_URL, help=f"Webhook de destino (por defecto {DEFAULT_URL}).")
        events = parser.add_subparsers(dest="event", required=True)

        status = events.add_parser("status", help="Estado de entrega de un mensaje enviado.")
        status.add_argument("target", help="wamid del mensaje, o #<id de pedido> para su último aviso enviado.")
        status.add_argument("status", choices=["delivered", "read", "failed"])
        status.add_argument("--code", type=int, default=FAILED_CODE, help="Código de error de Meta para failed.")

        message = events.add_parser("message", help="Mensaje de un cliente al número del negocio.")
        message.add_argument("phone", help="Celular de quien escribe, p. ej. 9 1234 5678.")
        message.add_argument("text")

    def handle(self, *args, event: str, url: str, **options):
        if not settings.WHATSAPP_APP_SECRET:
            raise CommandError(
                "Falta WHATSAPP_APP_SECRET en el .env: el webhook rechaza los eventos sin firma. "
                "En local sirve cualquier valor (ver README, \"Avisos por WhatsApp\")."
            )
        payload = self._status(**options) if event == "status" else self._message(**options)
        body = json.dumps(payload).encode()
        request = urllib.request.Request(
            url,
            data=body,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Hub-Signature-256": signature_for(body, settings.WHATSAPP_APP_SECRET),
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                code = response.status
        except urllib.error.HTTPError as error:
            raise CommandError(f"El webhook respondió HTTP {error.code}.") from error
        except urllib.error.URLError as error:
            raise CommandError(f"No se pudo conectar con {url}: {error.reason}") from error
        self.stdout.write(self.style.SUCCESS(f"Evento enviado ({event}): el webhook respondió HTTP {code}."))

    def _status(self, *, target: str, status: str, code: int, **options) -> dict:
        wamid = target
        if target.startswith("#"):
            message = (
                OutgoingMessage.objects.filter(order_id=target[1:], wamid__isnull=False).order_by("-sent_at").first()
            )
            if message is None:
                raise CommandError(f"El pedido {target} no tiene avisos enviados.")
            wamid = message.wamid
            self.stdout.write(f"Aviso {message.template} ({wamid}).")
        event = {"id": wamid, "status": status, "timestamp": str(int(time.time())), "recipient_id": "simulado"}
        if status == "failed":
            event["errors"] = [{"code": code, "title": "Simulado", "error_data": {"details": "Evento simulado"}}]
        return envelope({"statuses": [event]})

    def _message(self, *, phone: str, text: str, **options) -> dict:
        try:
            normalized = normalize_cl_mobile(phone)
        except InvalidMobileError as error:
            raise CommandError("El celular no es válido: usa un celular chileno, p. ej. 9 1234 5678.") from error
        sender = normalized.removeprefix("+")
        return envelope(
            {
                "contacts": [{"wa_id": sender, "profile": {"name": "Simulado"}}],
                "messages": [
                    {
                        "from": sender,
                        "id": f"wamid.simulado.{uuid.uuid4().hex}",
                        "timestamp": str(int(time.time())),
                        "type": "text",
                        "text": {"body": text},
                    }
                ],
            }
        )
