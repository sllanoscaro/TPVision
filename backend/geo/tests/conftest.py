import io
import json
import urllib.parse
from unittest import mock

import pytest


class FakeUrlopen:
    """Reemplaza `urllib.request.urlopen`: entrega respuestas en orden y guarda las solicitudes."""

    def __init__(self):
        self.responses: list = []
        self.requests: list = []

    def queue(self, *bodies) -> None:
        self.responses.extend(bodies)

    def __call__(self, req, timeout=None):
        self.requests.append({"req": req, "timeout": timeout})
        body = self.responses.pop(0)
        if isinstance(body, BaseException):
            raise body
        return io.BytesIO(json.dumps(body).encode())

    def query(self, index: int = -1) -> dict:
        url = self.requests[index]["req"]
        return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))

    def payload(self, index: int = -1) -> dict:
        return json.loads(self.requests[index]["req"].data)


@pytest.fixture
def google_http(settings):
    settings.GOOGLE_MAPS_API_KEY = "clave-de-prueba"
    fake = FakeUrlopen()
    with mock.patch("geo.google.urllib.request.urlopen", fake):
        yield fake
