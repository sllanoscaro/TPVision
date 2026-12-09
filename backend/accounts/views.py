from django.utils.decorators import method_decorator
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.response import Response
from rest_framework.views import APIView


@method_decorator(ensure_csrf_cookie, name="dispatch")
class MeView(APIView):
    """Datos de la persona autenticada. El frontend decide el acceso con esta vista.

    - 401: no hay sesión.
    - 403: hay sesión, pero el correo no está (o ya no está) autorizado.

    También entrega la cookie CSRF que necesita el formulario de ingreso.
    """

    def get(self, request):
        user = request.user
        return Response(
            {
                "email": user.email,
                "name": user.get_full_name() or user.email,
            }
        )
