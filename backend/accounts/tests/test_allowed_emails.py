"""Flujo completo de retorno desde Google con la lista ALLOWED_EMAILS.

Se ejecuta el flujo real de allauth (inicio, estado, retorno y adaptador) y solo
se simula el intercambio del código con Google.
"""

from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from allauth.socialaccount.providers.google.views import GoogleOAuth2Adapter
from django.contrib.auth import get_user_model

from .conftest import FRONTEND_HOST

User = get_user_model()

CALLBACK_URL = "/ingreso"


def start_flow(client) -> str:
    response = client.post(
        "/_allauth/browser/v1/auth/provider/redirect",
        {"provider": "google", "callback_url": CALLBACK_URL, "process": "login"},
        HTTP_HOST=FRONTEND_HOST,
    )
    assert response.status_code == 302
    return parse_qs(urlparse(response["Location"]).query)["state"][0]


def google_returns(client, *, email: str, verified: bool = True):
    """Simula que Google devuelve una cuenta y completa el retorno."""
    state = start_flow(client)
    userinfo = {
        "sub": "1234567890",
        "email": email,
        "email_verified": verified,
        "name": "Persona de Prueba",
        "given_name": "Persona",
        "family_name": "de Prueba",
    }
    with (
        mock.patch.object(
            GoogleOAuth2Adapter, "get_access_token_data", return_value={"access_token": "tok"}
        ),
        mock.patch.object(GoogleOAuth2Adapter, "_fetch_user_info", return_value=userinfo),
    ):
        return client.get(
            "/accounts/google/login/callback/",
            {"state": state, "code": "codigo-de-prueba"},
            HTTP_HOST=FRONTEND_HOST,
        )


def redirect_target(response):
    assert response.status_code == 302
    location = urlparse(response["Location"])
    return location.path, parse_qs(location.query)


def is_logged_in(client) -> bool:
    session = client.get("/_allauth/browser/v1/auth/session", HTTP_HOST=FRONTEND_HOST)
    return session.json()["meta"]["is_authenticated"]


pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("google_app")]


def test_correo_autorizado_inicia_sesion(client, allowed_emails):
    allowed_emails("admin@example.com")

    response = google_returns(client, email="admin@example.com")

    path, query = redirect_target(response)
    assert path == CALLBACK_URL
    assert "error" not in query
    assert is_logged_in(client)
    assert User.objects.filter(email="admin@example.com").count() == 1


@pytest.mark.parametrize(
    ("configured", "from_google"),
    [
        ("admin@example.com", "Admin@Example.COM"),
        ("ADMIN@example.com", "admin@example.com"),
    ],
)
def test_correo_autorizado_con_mayusculas_distintas(client, allowed_emails, configured, from_google):
    allowed_emails(configured)

    response = google_returns(client, email=from_google)

    _, query = redirect_target(response)
    assert "error" not in query
    assert is_logged_in(client)


def test_correo_no_autorizado_se_rechaza_sin_crear_usuario(client, allowed_emails):
    allowed_emails("admin@example.com")

    response = google_returns(client, email="otra.persona@example.com")

    path, query = redirect_target(response)
    assert path == CALLBACK_URL
    assert query["error"] == ["not_allowed"]
    assert not is_logged_in(client)
    assert User.objects.count() == 0


def test_correo_no_verificado_se_rechaza_sin_crear_usuario(client, allowed_emails):
    allowed_emails("admin@example.com")

    response = google_returns(client, email="admin@example.com", verified=False)

    path, query = redirect_target(response)
    assert path == CALLBACK_URL
    assert query["error"] == ["email_not_verified"]
    assert not is_logged_in(client)
    assert User.objects.count() == 0


def test_lista_vacia_rechaza_a_todos(client, allowed_emails):
    allowed_emails()

    response = google_returns(client, email="admin@example.com")

    _, query = redirect_target(response)
    assert query["error"] == ["not_allowed"]
    assert not is_logged_in(client)
    assert User.objects.count() == 0


def test_autorizacion_cancelada_en_google_vuelve_al_ingreso(client, allowed_emails):
    allowed_emails("admin@example.com")
    state = start_flow(client)

    response = client.get(
        "/accounts/google/login/callback/",
        {"state": state, "error": "access_denied"},
        HTTP_HOST=FRONTEND_HOST,
    )

    path, query = redirect_target(response)
    assert path == CALLBACK_URL
    assert query["error"] == ["cancelled"]
    assert not is_logged_in(client)
    assert User.objects.count() == 0
