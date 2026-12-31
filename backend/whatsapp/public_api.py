"""API del formulario web de pedido (decisión 5 del diseño del change
pedidos-por-whatsapp).

Es pública: la página se abre sin iniciar sesión. El token del enlace, en el
encabezado X-Order-Token, es lo único que da acceso, y solo a ese formulario. La
sesión del administrador no se mira, así que tampoco hace falta CSRF.
"""

from django.db import transaction
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import ordering
from .order_forms import another_form, contact_url, find_form, form_state

LIMIT_DETAIL = (
    f"Ya tienes {ordering.MAX_PENDING} pedidos por confirmar, así que no registramos otro."
)


class PublicFormView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        return response

    def _form(self, *, lock: bool = False):
        return find_form(self.request.headers.get("X-Order-Token", ""), lock=lock)

    @staticmethod
    def _unknown() -> Response:
        return Response(
            {"status": "unknown", "contact_url": contact_url()}, status=status.HTTP_404_NOT_FOUND
        )


class OrderFormView(PublicFormView):
    """`/api/order-form/`: los datos del formulario y su envío.

    Un envío que ya no corresponde responde con la situación del enlace: 200 si ese
    pedido ya se hizo (un envío repetido) y 409 en los demás casos.
    """

    def get(self, request):
        form = self._form()
        return Response(form_state(form)) if form is not None else self._unknown()

    def post(self, request):
        data = request.data if isinstance(request.data, dict) else {}
        try:
            with transaction.atomic():
                form = self._form(lock=True)
                if form is None:
                    return self._unknown()
                ordering.submit(form, data)
                return Response(form_state(form), status=status.HTTP_201_CREATED)
        except ordering.InvalidForm as error:
            return Response(error.errors, status=status.HTTP_400_BAD_REQUEST)
        except ordering.TooManyPending:
            return Response({"code": "limit", "detail": LIMIT_DETAIL}, status=status.HTTP_409_CONFLICT)
        except ordering.FormClosed:
            return self._closed()

    def _closed(self) -> Response:
        with transaction.atomic():
            form = self._form(lock=True)
            if form is None:
                return self._unknown()
            ordering.resend_outdated(form)
            state = form_state(form)
        used = state["status"] == "used"
        return Response(state, status=status.HTTP_200_OK if used else status.HTTP_409_CONFLICT)


class AnotherOrderFormView(PublicFormView):
    """`/api/order-form/another/`: otro enlace, después de un pedido enviado."""

    def post(self, request):
        with transaction.atomic():
            form = self._form(lock=True)
            if form is None:
                return self._unknown()
            state = form_state(form)
            if not state.get("can_order_again"):
                return Response(state, status=status.HTTP_409_CONFLICT)
            return Response({"token": str(another_form(form).token)}, status=status.HTTP_201_CREATED)
