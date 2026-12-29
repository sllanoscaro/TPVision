"""Emisores de mensajes de WhatsApp (decisión 4 del diseño).

- `CloudApiSender` llama a la Cloud API de Meta con la biblioteca estándar.
- `FakeSender` solo registra en el log: es el emisor por defecto, para que el
  entorno local nunca escriba a clientes reales.

Ambos devuelven un `SendResult`, sin lanzar excepciones. Los motivos de error van
en español y nunca incluyen credenciales.
"""

import json
import logging
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass

from django.conf import settings

logger = logging.getLogger(__name__)

LANGUAGE = "es_CL"
TIMEOUT_SECONDS = 10

# Códigos de Meta que se reintentan: límites de tasa y fallas temporales.
TRANSIENT_CODES = {
    130429: "Meta limitó la cantidad de envíos por segundo.",
    131000: "Meta no pudo enviar el mensaje por un error desconocido.",
    131016: "El servicio de WhatsApp no está disponible temporalmente.",
    131056: "Se enviaron demasiados mensajes seguidos a este celular.",
    4: "La app de Meta alcanzó su límite de llamadas.",
    80007: "La cuenta de WhatsApp Business alcanzó su límite de envíos.",
}

# Códigos permanentes con un motivo propio. Cualquier otro también es permanente.
PERMANENT_CODES = {
    131026: "El celular no puede recibir mensajes de WhatsApp.",
    131047: "Pasaron más de 24 horas desde el último mensaje del cliente.",
    131049: "Meta no entregó el mensaje para limitar los mensajes que recibe el cliente.",
    131050: "El cliente dejó de aceptar mensajes de marketing del negocio desde WhatsApp.",
    132000: "Las variables del aviso no coinciden con la plantilla de Meta.",
    132001: "La plantilla no existe en Meta o aún no está aprobada.",
    132015: "Meta pausó la plantilla por baja calidad.",
    132016: "Meta desactivó la plantilla de forma permanente.",
    190: "Las credenciales de Meta vencieron o no son válidas.",
    131005: "La app de Meta no tiene permiso para enviar mensajes.",
    368: "Meta restringió la cuenta de WhatsApp Business.",
    131008: "Meta rechazó el mensaje porque le falta un dato.",
    131009: "Meta rechazó uno de los datos del mensaje.",
    132068: "Meta bloqueó el formulario de pedido.",
    132069: "Meta limitó los envíos del formulario de pedido.",
    139000: "Meta bloqueó el formulario de pedido por una revisión de integridad.",
}

# Rechazos de un mensaje con formulario que no afectan a un texto simple.
FLOW_ERROR_CODES = {"100", "131008", "131009", "132068", "132069", "139000"}

NETWORK_REASON = "No se pudo conectar con Meta."
CREDENTIALS_REASON = PERMANENT_CODES[190]


@dataclass(frozen=True)
class SendResult:
    wamid: str | None = None
    transient: bool = False
    error_code: str = ""
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.wamid is not None


def error_reason(code: int | None, fallback: str = "") -> tuple[bool, str]:
    """(¿transitorio?, motivo en español) de un código de error de Meta."""
    if code in TRANSIENT_CODES:
        return True, TRANSIENT_CODES[code]
    if code in PERMANENT_CODES:
        return False, PERMANENT_CODES[code]
    detail = f": {fallback}" if fallback else "."
    return False, f"Meta rechazó el mensaje (código {code}){detail}"[:300]


def recipient(phone: str) -> str:
    """La Cloud API recibe el número sin "+": +56912345678 -> 56912345678."""
    return phone.removeprefix("+")


def masked(phone: str) -> str:
    """Para los logs: +56912345678 -> +5691234****."""
    return phone[:-4] + "****" if len(phone) > 4 else "****"


def template_body(phone: str, template: str, params: dict[str, str]) -> dict:
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient(phone),
        "type": "template",
        "template": {
            "name": template,
            "language": {"code": LANGUAGE},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "parameter_name": name, "text": value} for name, value in params.items()
                    ],
                }
            ],
        },
    }


def text_body(phone: str, text: str) -> dict:
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient(phone),
        "type": "text",
        "text": {"preview_url": True, "body": text},
    }


def interactive_body(phone: str, text: str, interactive: dict) -> dict:
    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient(phone),
        "type": "interactive",
        "interactive": {"type": interactive["type"], "body": {"text": text}, "action": interactive["action"]},
    }


class CloudApiSender:
    simulated = False

    def send_template(self, phone: str, template: str, params: dict[str, str]) -> SendResult:
        return self._post(template_body(phone, template, params), f"plantilla {template}", phone)

    def send_text(self, phone: str, text: str) -> SendResult:
        return self._post(text_body(phone, text), "texto", phone)

    def send_interactive(self, phone: str, text: str, interactive: dict) -> SendResult:
        return self._post(interactive_body(phone, text, interactive), f"mensaje {interactive['type']}", phone)

    def _post(self, body: dict, what: str, phone: str) -> SendResult:
        url = (
            f"https://graph.facebook.com/{settings.WHATSAPP_GRAPH_VERSION}/"
            f"{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
        )
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            method="POST",
            headers={
                "Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}",
                "Content-Type": "application/json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                payload = json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as error:
            result = self._http_error(error)
        except (urllib.error.URLError, TimeoutError, OSError):
            result = SendResult(transient=True, error_code="network", reason=NETWORK_REASON)
        except ValueError:
            result = SendResult(transient=True, error_code="invalid_response", reason="Meta respondió algo inesperado.")
        else:
            wamid = (payload.get("messages") or [{}])[0].get("id")
            if wamid:
                logger.info("WhatsApp: %s aceptado por Meta para %s (%s)", what, masked(phone), wamid)
                return SendResult(wamid=wamid)
            result = SendResult(transient=True, error_code="invalid_response", reason="Meta no devolvió el identificador del mensaje.")
        logger.warning("WhatsApp: %s a %s falló [%s]: %s", what, masked(phone), result.error_code, result.reason)
        return result

    @staticmethod
    def _http_error(error: urllib.error.HTTPError) -> SendResult:
        try:
            detail = json.loads(error.read() or b"{}").get("error") or {}
        except ValueError:
            detail = {}
        code = detail.get("code")
        if isinstance(code, int):
            details = (detail.get("error_data") or {}).get("details") or detail.get("message") or ""
            transient, reason = error_reason(code, details)
            # Un 5xx con un código desconocido sigue siendo una falla del servidor.
            transient = transient or (error.code >= 500 and code not in PERMANENT_CODES)
            return SendResult(transient=transient, error_code=str(code), reason=reason)
        if error.code == 401:
            return SendResult(error_code="http_401", reason=CREDENTIALS_REASON)
        if error.code >= 500 or error.code == 429:
            return SendResult(
                transient=True,
                error_code=f"http_{error.code}",
                reason=f"Meta respondió con un error temporal (HTTP {error.code}).",
            )
        return SendResult(error_code=f"http_{error.code}", reason=f"Meta rechazó el mensaje (HTTP {error.code}).")


class FakeSender:
    """No llama a Meta: registra el mensaje y devuelve un identificador ficticio."""

    simulated = True

    def send_template(self, phone: str, template: str, params: dict[str, str]) -> SendResult:
        return self._accept(f"plantilla {template}", phone)

    def send_text(self, phone: str, text: str) -> SendResult:
        return self._accept("texto", phone)

    def send_interactive(self, phone: str, text: str, interactive: dict) -> SendResult:
        return self._accept(f"mensaje {interactive['type']}", phone)

    @staticmethod
    def _accept(what: str, phone: str) -> SendResult:
        wamid = f"fake.{uuid.uuid4().hex}"
        logger.info("WhatsApp simulado: %s para %s (%s), sin llamar a Meta", what, masked(phone), wamid)
        return SendResult(wamid=wamid)


def get_sender() -> CloudApiSender | FakeSender:
    return CloudApiSender() if settings.WHATSAPP_SENDER == "cloud" else FakeSender()
