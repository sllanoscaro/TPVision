from urllib.parse import parse_qs, urlparse

import pytest

from .conftest import FRONTEND_HOST

REDIRECT_URL = "/_allauth/browser/v1/auth/provider/redirect"


@pytest.mark.django_db
def test_inicio_del_flujo_redirige_a_google_con_retorno_en_localhost_5173(client, google_app):
    response = client.post(
        REDIRECT_URL,
        {"provider": "google", "callback_url": "/ingreso", "process": "login"},
        HTTP_HOST=FRONTEND_HOST,
    )

    assert response.status_code == 302
    location = urlparse(response["Location"])
    assert location.netloc == "accounts.google.com"
    query = parse_qs(location.query)
    assert query["redirect_uri"] == ["http://localhost:5173/accounts/google/login/callback/"]
    assert query["client_id"] == [google_app["client_id"]]
    assert set(query["scope"][0].split()) == {"openid", "email", "profile"}


@pytest.mark.django_db
def test_solo_se_ofrece_google_sin_contrasenas(client):
    response = client.get("/_allauth/browser/v1/auth/session", HTTP_HOST=FRONTEND_HOST)

    flows = response.json()["data"]["flows"]
    assert {flow["id"] for flow in flows} <= {"provider_redirect", "provider_token"}
    assert all(flow.get("providers") == ["google"] for flow in flows)


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path",
    [
        "/_allauth/browser/v1/auth/login",
        "/_allauth/browser/v1/auth/signup",
        "/_allauth/browser/v1/auth/password/request",
        "/accounts/login/",
        "/accounts/signup/",
    ],
)
def test_no_existen_rutas_de_registro_ni_contrasena(client, path):
    response = client.post(path, {}, HTTP_HOST=FRONTEND_HOST)
    assert response.status_code == 404
