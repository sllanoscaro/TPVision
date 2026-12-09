"""Lista de correos autorizados (variable de entorno ALLOWED_EMAILS)."""

from django.conf import settings


def is_email_allowed(email: str | None) -> bool:
    """Indica si el correo está en la lista, sin distinguir mayúsculas.

    Se lee `settings.ALLOWED_EMAILS` en cada llamada para que retirar un correo
    (y reiniciar) corte también las sesiones abiertas.
    """
    if not email:
        return False
    return email.strip().lower() in settings.ALLOWED_EMAILS


def user_has_access(user) -> bool:
    return bool(
        user
        and user.is_authenticated
        and user.is_active
        and is_email_allowed(user.email)
    )
