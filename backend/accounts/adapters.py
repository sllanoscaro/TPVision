from allauth.socialaccount.adapter import DefaultSocialAccountAdapter
from django.core.exceptions import ValidationError

from .allowlist import is_email_allowed

# Códigos que el frontend recibe como ?error=<código> en /ingreso.
ERROR_EMAIL_NOT_VERIFIED = "email_not_verified"
ERROR_NOT_ALLOWED = "not_allowed"


def verified_email(sociallogin) -> str | None:
    """Devuelve el correo principal de la cuenta de Google si está verificado."""
    email = (sociallogin.user.email or "").strip()
    if not email:
        return None
    for address in sociallogin.email_addresses:
        if address.email.strip().lower() == email.lower() and address.verified:
            return email
    return None


class AllowedEmailSocialAccountAdapter(DefaultSocialAccountAdapter):
    """Solo deja ingresar cuentas con correo verificado y presente en ALLOWED_EMAILS.

    `pre_social_login` se ejecuta antes de crear o iniciar sesión con el usuario.
    En modo headless, la ValidationError se convierte en una redirección a la
    URL de retorno del frontend con ?error=<código>, sin crear el usuario.
    """

    def pre_social_login(self, request, sociallogin):
        email = verified_email(sociallogin)
        if email is None:
            raise ValidationError(
                "El correo de la cuenta de Google no está verificado.",
                code=ERROR_EMAIL_NOT_VERIFIED,
            )
        if not is_email_allowed(email):
            raise ValidationError(
                "Esta cuenta de Google no tiene acceso.",
                code=ERROR_NOT_ALLOWED,
            )
        super().pre_social_login(request, sociallogin)

    def is_open_for_signup(self, request, sociallogin):
        # Segunda barrera: nunca abrir el registro a un correo no autorizado.
        email = verified_email(sociallogin)
        return email is not None and is_email_allowed(email)
