"""Configuración de producción frente a la de desarrollo (spec `deployment`).

Cada prueba carga `config.settings` en un subproceso con un entorno armado desde
cero: la configuración se evalúa al importarse y el proceso de pytest ya la
cargó con las variables de desarrollo.
"""

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]
HOST = "tpvision.example.org"

# Valores reconocibles para comprobar que ningún mensaje los filtra.
PRODUCTION_ENV = {
    "DJANGO_DEBUG": "false",
    "DJANGO_SECRET_KEY": "clave-secreta-de-prueba-123",
    "POSTGRES_PASSWORD": "clave-postgres-de-prueba-456",
    "PUBLIC_HOST": HOST,
}
SECRET_VALUES = ("clave-secreta-de-prueba-123", "clave-postgres-de-prueba-456")

SETUP = """
import json, sys, types
import django
django.setup()
from django.conf import settings
"""


def run(env: dict[str, str], code: str) -> subprocess.CompletedProcess:
    base = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": os.environ.get("HOME", "/tmp"),
        "PYTHONPATH": str(BACKEND_DIR),
        "DJANGO_SETTINGS_MODULE": "config.settings",
    }
    return subprocess.run(
        [sys.executable, "-c", textwrap.dedent(SETUP) + textwrap.dedent(code)],
        env=base | env,
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        timeout=60,
    )


def run_ok(env: dict[str, str], code: str) -> subprocess.CompletedProcess:
    result = run(env, code)
    assert result.returncode == 0, result.stderr
    return result


@pytest.mark.parametrize("missing", ["DJANGO_SECRET_KEY", "POSTGRES_PASSWORD", "PUBLIC_HOST"])
def test_produccion_no_arranca_sin_variable_obligatoria(missing):
    env = {k: v for k, v in PRODUCTION_ENV.items() if k != missing}

    result = run(env, "")

    assert result.returncode != 0
    assert "ImproperlyConfigured" in result.stderr
    assert missing in result.stderr
    for value in SECRET_VALUES:
        assert value not in result.stderr


def test_variable_obligatoria_solo_con_espacios_cuenta_como_faltante():
    result = run(PRODUCTION_ENV | {"PUBLIC_HOST": "   "}, "")

    assert result.returncode != 0
    assert "PUBLIC_HOST" in result.stderr


def test_produccion_acepta_solo_su_dominio_y_cookies_seguras():
    result = run_ok(
        PRODUCTION_ENV,
        """
        print(json.dumps({
            "debug": settings.DEBUG,
            "hosts": settings.ALLOWED_HOSTS,
            "csrf_origins": settings.CSRF_TRUSTED_ORIGINS,
            "proxy_header": list(settings.SECURE_PROXY_SSL_HEADER),
            "session_secure": settings.SESSION_COOKIE_SECURE,
            "csrf_secure": settings.CSRF_COOKIE_SECURE,
        }))
        """,
    )

    assert json.loads(result.stdout) == {
        "debug": False,
        "hosts": [HOST],
        "csrf_origins": [f"https://{HOST}"],
        "proxy_header": ["HTTP_X_FORWARDED_PROTO", "https"],
        "session_secure": True,
        "csrf_secure": True,
    }


def test_produccion_rechaza_otro_host_con_400():
    result = run_ok(
        PRODUCTION_ENV,
        f"""
        from django.test import Client
        client = Client()
        other = client.get("/api/me/", HTTP_HOST="otro.example.com")
        own = client.get("/api/me/", HTTP_HOST="{HOST}", HTTP_X_FORWARDED_PROTO="https")
        print(json.dumps([other.status_code, own.status_code]))
        """,
    )

    other, own = json.loads(result.stdout)
    assert other == 400
    assert own in (401, 403)  # Llega a la aplicación: sin sesión no entrega datos.
    assert "DisallowedHost" in result.stderr  # Queda registrado en el log.


def test_produccion_emite_cookie_csrf_con_secure():
    result = run_ok(
        PRODUCTION_ENV,
        f"""
        from django.http import HttpResponse
        from django.test import Client, override_settings
        from django.urls import path
        from django.views.decorators.csrf import ensure_csrf_cookie

        urls = types.ModuleType("urls_prueba")
        urls.urlpatterns = [path("cookie/", ensure_csrf_cookie(lambda r: HttpResponse("ok")))]
        sys.modules["urls_prueba"] = urls

        with override_settings(ROOT_URLCONF="urls_prueba"):
            response = Client().get("/cookie/", HTTP_HOST="{HOST}", HTTP_X_FORWARDED_PROTO="https")
        print(json.dumps(bool(response.cookies["csrftoken"]["secure"])))
        """,
    )

    assert json.loads(result.stdout) is True


def test_error_500_sin_detalles_y_registrado_en_el_log():
    result = run_ok(
        PRODUCTION_ENV,
        f"""
        from django.test import Client, override_settings
        from django.urls import path

        def falla(request):
            raise RuntimeError("detalle-interno-789")

        urls = types.ModuleType("urls_prueba")
        urls.urlpatterns = [path("falla/", falla)]
        sys.modules["urls_prueba"] = urls

        with override_settings(ROOT_URLCONF="urls_prueba"):
            client = Client(raise_request_exception=False)
            response = client.get("/falla/", HTTP_HOST="{HOST}", HTTP_X_FORWARDED_PROTO="https")
        print(json.dumps([response.status_code, response.content.decode()]))
        """,
    )

    status, body = json.loads(result.stdout)
    assert status == 500
    assert "detalle-interno-789" not in body
    assert "Traceback" not in body
    assert "Internal Server Error" in result.stderr
    assert "detalle-interno-789" in result.stderr
    for value in SECRET_VALUES:
        assert value not in body
        assert value not in result.stderr


def test_desarrollo_sin_cambios_por_defecto():
    result = run_ok(
        {},
        """
        print(json.dumps({
            "debug": settings.DEBUG,
            "hosts": settings.ALLOWED_HOSTS,
            "csrf_origins": settings.CSRF_TRUSTED_ORIGINS,
            "proxy_header": getattr(settings, "SECURE_PROXY_SSL_HEADER", None),
            "session_secure": settings.SESSION_COOKIE_SECURE,
            "csrf_secure": settings.CSRF_COOKIE_SECURE,
        }))
        """,
    )

    assert json.loads(result.stdout) == {
        "debug": True,
        "hosts": ["localhost", "backend"],
        "csrf_origins": ["http://localhost:5173"],
        "proxy_header": None,
        "session_secure": False,
        "csrf_secure": False,
    }


def test_desarrollo_con_acceso_remoto_por_tailscale():
    result = run_ok(
        {"REMOTE_HOST": "mi-pc.tail1234.ts.net"},
        """
        print(json.dumps({
            "hosts": settings.ALLOWED_HOSTS,
            "csrf_origins": settings.CSRF_TRUSTED_ORIGINS,
            "proxy_header": list(settings.SECURE_PROXY_SSL_HEADER),
        }))
        """,
    )

    assert json.loads(result.stdout) == {
        "hosts": ["localhost", "backend", "mi-pc.tail1234.ts.net"],
        "csrf_origins": ["http://localhost:5173", "https://mi-pc.tail1234.ts.net"],
        "proxy_header": ["HTTP_X_FORWARDED_PROTO", "https"],
    }


def test_produccion_no_registra_401_como_error():
    result = run_ok(
        PRODUCTION_ENV,
        f"""
        from django.test import Client
        response = Client().get("/api/me/", HTTP_HOST="{HOST}", HTTP_X_FORWARDED_PROTO="https")
        print(response.status_code)
        """,
    )

    assert result.stdout.strip() in ("401", "403")
    assert "django.request" not in result.stderr


# --- Formularios de pedido por WhatsApp ---------------------------------------------


def test_el_modo_de_los_formularios_solo_admite_dos_valores():
    show = "print(settings.WHATSAPP_FLOW_MODE)"
    assert run_ok({}, show).stdout.strip() == "published"
    assert run_ok({"WHATSAPP_FLOW_MODE": "Draft"}, show).stdout.strip() == "draft"
    result = run({"WHATSAPP_FLOW_MODE": "borrador"}, show)
    assert result.returncode != 0
    assert "WHATSAPP_FLOW_MODE" in result.stderr


def test_sin_los_formularios_la_aplicacion_arranca():
    show = "print(repr(settings.WHATSAPP_ORDER_FLOW_ID + settings.WHATSAPP_NEW_CUSTOMER_FLOW_ID))"
    assert run_ok({}, show).stdout.strip() == "''"
