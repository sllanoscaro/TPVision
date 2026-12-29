"""Webhook de WhatsApp: público, sin sesión, verificado con el token y la firma
de Meta (decisión 5 del diseño)."""

import hashlib
import hmac
import json
import logging

from django.conf import settings
from django.http import HttpResponse, HttpResponseBadRequest, HttpResponseForbidden
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from . import webhook

logger = logging.getLogger(__name__)


def signature_for(body: bytes, secret: str) -> str:
    """Firma que Meta envía en X-Hub-Signature-256: "sha256=<hex>"."""
    return "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()


def valid_signature(body: bytes, header: str) -> bool:
    secret = settings.WHATSAPP_APP_SECRET
    if not secret or not header:
        return False
    return hmac.compare_digest(signature_for(body, secret), header)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def whatsapp_webhook(request):
    if request.method == "GET":
        expected = settings.WHATSAPP_VERIFY_TOKEN
        token = request.GET.get("hub.verify_token", "")
        if request.GET.get("hub.mode") == "subscribe" and expected and hmac.compare_digest(token, expected):
            return HttpResponse(request.GET.get("hub.challenge", ""), content_type="text/plain")
        return HttpResponseForbidden()

    # La firma se calcula sobre el cuerpo crudo, antes de parsearlo.
    if not valid_signature(request.body, request.headers.get("X-Hub-Signature-256", "")):
        logger.warning("WhatsApp: evento del webhook rechazado por firma inválida")
        return HttpResponseForbidden()
    try:
        payload = json.loads(request.body)
    except ValueError:
        return HttpResponseBadRequest()
    if not isinstance(payload, dict):
        return HttpResponseBadRequest()
    webhook.process(payload)
    return HttpResponse("OK", content_type="text/plain")
