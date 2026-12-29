"""Cliente de la Cloud API sin red: se simula `urlopen` (tarea 3.1)."""

import io
import json
import logging
import urllib.error
from unittest import mock

import pytest

from whatsapp import cloud_api
from whatsapp.cloud_api import CloudApiSender, FakeSender, get_sender

TOKEN = "token-secreto-de-prueba"
PARAMS = {"nombre": "María González", "bolsas": "20 bolsas"}


@pytest.fixture(autouse=True)
def cloud_settings(settings):
    settings.WHATSAPP_SENDER = "cloud"
    settings.WHATSAPP_ACCESS_TOKEN = TOKEN
    settings.WHATSAPP_PHONE_NUMBER_ID = "1122334455"
    settings.WHATSAPP_GRAPH_VERSION = "v26.0"


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def ok_response(wamid="wamid.ABC"):
    return FakeResponse(json.dumps({"messages": [{"id": wamid}]}).encode())


def http_error(status: int, body: dict | None = None):
    raw = json.dumps(body).encode() if body is not None else b"<html>error</html>"
    return urllib.error.HTTPError("https://graph.facebook.com", status, "error", {}, io.BytesIO(raw))


def meta_error(code: int, status: int = 400, details: str = "detalle"):
    return http_error(status, {"error": {"message": "mensaje", "code": code, "error_data": {"details": details}}})


def test_cuerpo_exacto_de_una_plantilla():
    with mock.patch("urllib.request.urlopen", return_value=ok_response()) as urlopen:
        result = CloudApiSender().send_template("+56912345678", "pedido_entregado", PARAMS)

    assert result.ok and result.wamid == "wamid.ABC"
    request = urlopen.call_args.args[0]
    assert urlopen.call_args.kwargs["timeout"] == 10
    assert request.full_url == "https://graph.facebook.com/v26.0/1122334455/messages"
    assert request.get_header("Authorization") == f"Bearer {TOKEN}"
    assert json.loads(request.data) == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "56912345678",
        "type": "template",
        "template": {
            "name": "pedido_entregado",
            "language": {"code": "es_CL"},
            "components": [
                {
                    "type": "body",
                    "parameters": [
                        {"type": "text", "parameter_name": "nombre", "text": "María González"},
                        {"type": "text", "parameter_name": "bolsas", "text": "20 bolsas"},
                    ],
                }
            ],
        },
    }


def test_cuerpo_exacto_de_un_texto():
    with mock.patch("urllib.request.urlopen", return_value=ok_response()) as urlopen:
        CloudApiSender().send_text("+56912345678", "Hola, escríbenos aquí: https://wa.me/56987654321")

    assert json.loads(urlopen.call_args.args[0].data) == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "56912345678",
        "type": "text",
        "text": {"preview_url": True, "body": "Hola, escríbenos aquí: https://wa.me/56987654321"},
    }


def test_cuerpo_exacto_de_un_mensaje_interactivo():
    interactive = {"type": "button", "action": {"buttons": [{"type": "reply", "reply": {"id": "a", "title": "Sí"}}]}}
    with mock.patch("urllib.request.urlopen", return_value=ok_response()) as urlopen:
        result = CloudApiSender().send_interactive("+56912345678", "¿Es correcto?", interactive)

    assert result.ok
    assert json.loads(urlopen.call_args.args[0].data) == {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": "56912345678",
        "type": "interactive",
        "interactive": {"type": "button", "body": {"text": "¿Es correcto?"}, "action": interactive["action"]},
    }


@pytest.mark.parametrize(
    ("error", "transient", "code", "reason"),
    [
        (meta_error(130429), True, "130429", "Meta limitó la cantidad de envíos por segundo."),
        (meta_error(131026), False, "131026", "El celular no puede recibir mensajes de WhatsApp."),
        (meta_error(132001, status=404), False, "132001", "La plantilla no existe en Meta o aún no está aprobada."),
        (meta_error(132068), False, "132068", "Meta bloqueó el formulario de pedido."),
        (meta_error(190, status=401), False, "190", "Las credenciales de Meta vencieron o no son válidas."),
        (http_error(503), True, "http_503", "Meta respondió con un error temporal (HTTP 503)."),
        (http_error(401), False, "http_401", "Las credenciales de Meta vencieron o no son válidas."),
        (meta_error(999999, details="otro problema"), False, "999999", "Meta rechazó el mensaje (código 999999): otro problema"),
        (meta_error(999999, status=502), True, "999999", "Meta rechazó el mensaje (código 999999): detalle"),
        (TimeoutError(), True, "network", "No se pudo conectar con Meta."),
        (urllib.error.URLError("sin red"), True, "network", "No se pudo conectar con Meta."),
    ],
)
def test_clasificacion_de_errores(error, transient, code, reason):
    with mock.patch("urllib.request.urlopen", side_effect=error):
        result = CloudApiSender().send_template("+56912345678", "pedido_confirmado", PARAMS)

    assert not result.ok
    assert (result.transient, result.error_code, result.reason) == (transient, code, reason)


def test_el_token_no_aparece_en_motivos_ni_logs(caplog):
    caplog.set_level(logging.DEBUG)
    results = []
    for error in (meta_error(190, status=401), http_error(500), TimeoutError()):
        with mock.patch("urllib.request.urlopen", side_effect=error):
            results.append(CloudApiSender().send_text("+56912345678", "Hola"))
    with mock.patch("urllib.request.urlopen", return_value=ok_response()):
        results.append(CloudApiSender().send_text("+56912345678", "Hola"))

    assert all(TOKEN not in result.reason for result in results)
    assert TOKEN not in caplog.text
    # El celular completo tampoco queda en los logs.
    assert "+56912345678" not in caplog.text and "+5691234****" in caplog.text


def test_respuesta_sin_identificador_es_transitoria():
    with mock.patch("urllib.request.urlopen", return_value=FakeResponse(b"{}")):
        result = CloudApiSender().send_text("+56912345678", "Hola")
    assert not result.ok and result.transient


def test_el_emisor_simulado_no_llama_a_meta(settings):
    settings.WHATSAPP_SENDER = "fake"
    with mock.patch("urllib.request.urlopen") as urlopen:
        sender = get_sender()
        result = sender.send_template("+56912345678", "pedido_confirmado", PARAMS)

    assert isinstance(sender, FakeSender) and sender.simulated
    assert result.ok and result.wamid.startswith("fake.")
    urlopen.assert_not_called()


def test_con_cloud_se_usa_la_cloud_api():
    assert isinstance(get_sender(), CloudApiSender)
    assert cloud_api.error_reason(131056)[0] is True
