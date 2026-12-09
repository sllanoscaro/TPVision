import pytest
from django.contrib.auth import get_user_model
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory, force_authenticate
from rest_framework.views import APIView

from accounts.permissions import IsAllowedUser

from .conftest import FRONTEND_HOST

User = get_user_model()
ME_URL = "/api/me/"


@pytest.fixture
def user(db):
    return User.objects.create(
        username="admin", email="Admin@Example.com", first_name="Ana", last_name="Pérez"
    )


@pytest.mark.django_db
def test_me_sin_sesion_responde_401_sin_datos(client, allowed_emails):
    allowed_emails("admin@example.com")

    response = client.get(ME_URL, HTTP_HOST=FRONTEND_HOST)

    assert response.status_code == 401
    assert set(response.json()) == {"detail"}


def test_me_con_sesion_autorizada_entrega_datos(client, user, allowed_emails):
    allowed_emails("admin@example.com")
    client.force_login(user)

    response = client.get(ME_URL, HTTP_HOST=FRONTEND_HOST)

    assert response.status_code == 200
    assert response.json() == {"email": "Admin@Example.com", "name": "Ana Pérez"}


def test_me_entrega_la_cookie_csrf(client, allowed_emails):
    allowed_emails("admin@example.com")

    response = client.get(ME_URL, HTTP_HOST=FRONTEND_HOST)

    assert "csrftoken" in response.cookies


def test_correo_retirado_de_la_lista_pierde_acceso_con_sesion_abierta(
    client, user, allowed_emails
):
    allowed_emails("admin@example.com")
    client.force_login(user)
    assert client.get(ME_URL, HTTP_HOST=FRONTEND_HOST).status_code == 200

    # Se retira el correo de ALLOWED_EMAILS (equivale a editar .env y reiniciar).
    allowed_emails("otra.persona@example.com")
    response = client.get(ME_URL, HTTP_HOST=FRONTEND_HOST)

    assert response.status_code == 403
    assert set(response.json()) == {"detail"}


def test_usuario_inactivo_no_tiene_acceso(client, user, allowed_emails):
    allowed_emails("admin@example.com")
    user.is_active = False
    user.save()
    client.force_login(user)

    assert client.get(ME_URL, HTTP_HOST=FRONTEND_HOST).status_code in (401, 403)


class EndpointDeNegocio(APIView):
    """Endpoint nuevo sin configuración de permisos propia."""

    def get(self, request):
        return Response({"dato": "sensible"})


def test_todo_endpoint_nuevo_queda_protegido_por_defecto(user, allowed_emails):
    allowed_emails("admin@example.com")
    assert EndpointDeNegocio().get_permissions()[0].__class__ is IsAllowedUser
    view = EndpointDeNegocio.as_view()
    factory = APIRequestFactory()

    anonymous = view(factory.get("/api/negocio/"))
    assert anonymous.status_code == 401
    assert "dato" not in anonymous.data

    request = factory.get("/api/negocio/")
    force_authenticate(request, user=user)
    assert view(request).status_code == 200
