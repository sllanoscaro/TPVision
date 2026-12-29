"""Simula eventos de Meta contra el webhook local, firmados con
WHATSAPP_APP_SECRET, para probar sin Meta (ver README, "Avisos por WhatsApp").

  python manage.py whatsapp_simulate status <wamid|#pedido> delivered|read|failed
  python manage.py whatsapp_simulate message <celular> "<texto>"
  python manage.py whatsapp_simulate button <wamid>
  python manage.py whatsapp_simulate form <celular> [--bags 10,0,5] [--date AAAA-MM-DD] [--window 18:00-21:00]
  python manage.py whatsapp_simulate tap <celular> accept|correct

`button` toca el botón de un aviso de cargamento o de una invitación enviados.
`#<pedido>` toma el último aviso enviado de ese pedido.
`form` responde el último formulario de pedido enviado a ese celular, y `tap` toca un
botón de su último resumen.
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
from whatsapp.order_flows import slot_names
from whatsapp.order_forms import Prefill, date_range, order_prefill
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

        form = events.add_parser("form", help="Respuesta del último formulario de pedido enviado a un celular.")
        form.add_argument("phone", help="Celular del cliente.")
        form.add_argument("--bags", help="Bolsas por producto, en el orden del formulario, p. ej. 10,0,5.")
        form.add_argument("--date", help="Fecha de entrega (por defecto, la del pedido o mañana).")
        form.add_argument("--window", help="Franja (por defecto, la del pedido o 09:00-12:00).")
        form.add_argument("--name", default="Cliente Simulado")
        form.add_argument("--address", default="Av. Alemania 0123")
        form.add_argument("--commune", choices=["TEMUCO", "PLC"], default="TEMUCO")
        form.add_argument("--notices", action="store_true", help="Acepta avisos de cargamento.")

        tap = events.add_parser("tap", help="Toque de un botón del último resumen enviado a un celular.")
        tap.add_argument("phone", help="Celular del cliente.")
        tap.add_argument("action", choices=["accept", "correct"])

    def handle(self, *args, event: str, url: str, **options):
        if not settings.WHATSAPP_APP_SECRET:
            raise CommandError(
                "Falta WHATSAPP_APP_SECRET en el .env: el webhook rechaza los eventos sin firma. "
                "En local sirve cualquier valor (ver README, \"Avisos por WhatsApp\")."
            )
        build = {
            "status": self._status,
            "message": self._message,
            "button": self._button,
            "form": self._form,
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

    def _form(self, *, phone: str, bags: str | None, date: str | None, window: str | None, **options) -> dict:
        normalized = self._mobile(phone)
        form = OrderForm.objects.filter(phone=normalized).select_related("order").last()
        if form is None:
            raise CommandError(f"No hay un formulario enviado a {normalized}. Prueba primero con «message».")
        current = order_prefill(form.order) if form.order else Prefill()
        if bags is not None:
            quantities = bags.split(",")
        elif form.order:
            quantities = [str(current.quantities.get(product, "")) for product in form.products]
        else:
            quantities = ["10"]
        data = {
            "token": str(form.token),
            "flow_token": str(form.token),
            **{name: "" for name in slot_names()},
            **dict(zip(slot_names(), quantities)),
            "date": date or current.date or date_range()[0].isoformat(),
            "window": window or current.window or "09:00-12:00",
            **{name: options[name] for name in ("name", "address", "commune", "notices")},
        }
        reply = {"name": "flow", "body": "Sent", "response_json": json.dumps(data)}
        return self._inbound(
            normalized, {"type": "interactive", "interactive": {"type": "nfm_reply", "nfm_reply": reply}}
        )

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
