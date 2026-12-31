"""Simula eventos de Meta contra el webhook local, firmados con
WHATSAPP_APP_SECRET, para probar sin Meta (ver README, "Avisos por WhatsApp").

  python manage.py whatsapp_simulate status <wamid|#pedido> delivered|read|failed
  python manage.py whatsapp_simulate message <celular> "<texto>"
  python manage.py whatsapp_simulate button <wamid>
  python manage.py whatsapp_simulate form <celular>
  python manage.py whatsapp_simulate tap <celular> accept|correct

`button` toca el botón de un aviso de cargamento o de una invitación enviados.
`#<pedido>` toma el último aviso enviado de ese pedido.
`form` no envía nada: muestra el enlace del último formulario de pedido de ese celular,
para abrirlo en el navegador. `tap` toca un botón de su último resumen.
"""

import json
import time
import urllib.error
import urllib.request
import uuid

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from customers.normalization import InvalidMobileError, normalize_cl_mobile
from whatsapp.broadcasts import TEMPLATES
from whatsapp.models import MessageKind, OrderForm, OutgoingMessage
from whatsapp.order_forms import form_url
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

        button = events.add_parser("button", help="Toque del botón de un aviso de cargamento o de una invitación.")
        button.add_argument("target", help="wamid del mensaje enviado.")

        form = events.add_parser("form", help="Muestra el enlace del último formulario enviado a un celular.")
        form.add_argument("phone", help="Celular del cliente.")

        tap = events.add_parser("tap", help="Toque de un botón del último resumen enviado a un celular.")
        tap.add_argument("phone", help="Celular del cliente.")
        tap.add_argument("action", choices=["accept", "correct"])

    def handle(self, *args, event: str, url: str, **options):
        if event == "form":
            self._print_link(options["phone"])
            return
        if not settings.WHATSAPP_APP_SECRET:
            raise CommandError(
                "Falta WHATSAPP_APP_SECRET en el .env: el webhook rechaza los eventos sin firma. "
                "En local sirve cualquier valor (ver README, \"Avisos por WhatsApp\")."
            )
        build = {
            "status": self._status,
            "message": self._message,
            "button": self._button,
            "tap": self._tap,
        }[event]
        payload = build(**options)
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

    @staticmethod
    def _mobile(phone: str) -> str:
        try:
            return normalize_cl_mobile(phone)
        except InvalidMobileError as error:
            raise CommandError("El celular no es válido: usa un celular chileno, p. ej. 9 1234 5678.") from error

    def _message(self, *, phone: str, text: str, **options) -> dict:
        return self._inbound(self._mobile(phone), {"type": "text", "text": {"body": text}})

    def _print_link(self, phone: str) -> None:
        normalized = self._mobile(phone)
        form = OrderForm.objects.filter(phone=normalized).last()
        if form is None:
            raise CommandError(f"No hay un formulario enviado a {normalized}. Prueba primero con «message».")
        self.stdout.write(form_url(form))

    def _tap(self, *, phone: str, action: str, **options) -> dict:
        normalized = self._mobile(phone)
        summary = OutgoingMessage.objects.filter(kind=MessageKind.ORDER_SUMMARY, phone=normalized).last()
        if summary is None:
            raise CommandError(f"No hay un resumen enviado a {normalized}.")
        replies = [button["reply"] for button in summary.interactive["action"]["buttons"]]
        reply = next(reply for reply in replies if f":{action}:" in reply["id"])
        return self._inbound(
            normalized,
            {
                "type": "interactive",
                "interactive": {"type": "button_reply", "button_reply": reply},
                "context": {"id": summary.wamid or ""},
            },
        )

    def _button(self, *, target: str, **options) -> dict:
        message = OutgoingMessage.objects.filter(wamid=target).first()
        label = next((t.button for t in TEMPLATES.values() if message and t.name == message.template), None)
        if label is None:
            raise CommandError("Ese wamid no es de un aviso de cargamento ni de una invitación enviados.")
        return self._inbound(
            message.phone,
            {"type": "button", "button": {"payload": label, "text": label}, "context": {"id": target}},
        )

    @staticmethod
    def _inbound(phone: str, content: dict) -> dict:
        sender = phone.removeprefix("+")
        return envelope(
            {
                "contacts": [{"wa_id": sender, "profile": {"name": "Simulado"}}],
                "messages": [
                    {
                        "from": sender,
                        "id": f"wamid.simulado.{uuid.uuid4().hex}",
                        "timestamp": str(int(time.time())),
                        **content,
                    }
                ],
            }
        )
