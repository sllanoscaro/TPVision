from rest_framework.permissions import BasePermission

from .allowlist import user_has_access


class IsAllowedUser(BasePermission):
    """Permiso por defecto de la API: sesión válida y correo autorizado.

    Se vuelve a comprobar la lista en cada solicitud, de modo que retirar un
    correo de ALLOWED_EMAILS corta también las sesiones ya abiertas.
    """

    message = "Esta cuenta no tiene acceso."
    code = "not_allowed"

    def has_permission(self, request, view):
        return user_has_access(request.user)
