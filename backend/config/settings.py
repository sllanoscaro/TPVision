"""Configuración de Django para TPVision.

Todos los valores sensibles o dependientes del entorno se leen de variables de
entorno (ver `.env.example` en la raíz del repositorio).
"""

import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "si", "sí", "on"}


def env_list(name: str) -> list[str]:
    return [item.strip() for item in os.environ.get(name, "").split(",") if item.strip()]


# DEBUG es el valor por defecto para el entorno local. Producción
# (compose.prod.yaml) fija DJANGO_DEBUG=false y exige las variables de
# PRODUCTION_REQUIRED.
DEBUG = env_bool("DJANGO_DEBUG", default=True)

PRODUCTION_REQUIRED = ("DJANGO_SECRET_KEY", "POSTGRES_PASSWORD", "PUBLIC_HOST")
if not DEBUG:
    # El mensaje nombra solo las variables que faltan, nunca valores.
    missing = [name for name in PRODUCTION_REQUIRED if not os.environ.get(name, "").strip()]
    if missing:
        raise ImproperlyConfigured(
            "Faltan variables de entorno de producción: " + ", ".join(missing)
        )

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "") or "solo-para-desarrollo-local-no-usar-en-produccion"

if DEBUG:
    # El navegador siempre entra por http://localhost:5173 (proxy de Vite),
    # que reenvía el encabezado Host. "backend" permite llamadas entre
    # contenedores.
    ALLOWED_HOSTS = ["localhost", "backend"]
    CSRF_TRUSTED_ORIGINS = ["http://localhost:5173"]

    # Acceso remoto opcional por HTTPS (p. ej. `tailscale serve`, ver README).
    # El proxy termina TLS y avisa con X-Forwarded-Proto; así allauth arma la
    # URI de retorno de Google con https. Solo se confía en ese encabezado si
    # hay REMOTE_HOST, porque sin proxy delante cualquiera podría enviarlo.
    REMOTE_HOST = os.environ.get("REMOTE_HOST", "").strip()
    if REMOTE_HOST:
        ALLOWED_HOSTS.append(REMOTE_HOST)
        CSRF_TRUSTED_ORIGINS.append(f"https://{REMOTE_HOST}")
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
else:
    # Producción detrás de Caddy (ver deploy/caddy/Caddyfile). El backend no publica
    # puertos: solo Caddy le habla, desde la red interna de Docker, así que el
    # X-Forwarded-Proto que envía es confiable.
    PUBLIC_HOST = os.environ["PUBLIC_HOST"].strip()
    ALLOWED_HOSTS = [PUBLIC_HOST]
    CSRF_TRUSTED_ORIGINS = [f"https://{PUBLIC_HOST}"]
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

    # Con DEBUG=False, Django solo manda los errores por correo a ADMINS (que no
    # existe). Así quedan en la salida del contenedor (docker compose logs).
    # django.request desde ERROR: los 401/403 de quien no tiene sesión (y del
    # healthcheck) no son errores; los 500 sí quedan.
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "simple": {"format": "{asctime} {levelname} {name}: {message}", "style": "{"},
        },
        "handlers": {
            "console": {"class": "logging.StreamHandler", "formatter": "simple"},
        },
        "loggers": {
            "django.request": {"handlers": ["console"], "level": "ERROR", "propagate": False},
            "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        },
    }

# Sin django.contrib.admin: su ingreso con contraseña sería una puerta
# alternativa al acceso con Google.
INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "allauth",
    "allauth.account",
    "allauth.socialaccount",
    "allauth.socialaccount.providers.google",
    "allauth.headless",
    "accounts",
    "customers",
    "products",
    "orders",
    "geo",
    "dispatch",
    "inventory",
    "forecast",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "allauth.account.middleware.AccountMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": os.environ.get("POSTGRES_DB", "tpvision"),
        "USER": os.environ.get("POSTGRES_USER", "tpvision"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = []  # Sin contraseñas propias: solo Google.

AUTHENTICATION_BACKENDS = [
    "allauth.account.auth_backends.AuthenticationBackend",
]

LANGUAGE_CODE = "es-cl"
TIME_ZONE = "America/Santiago"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"

MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.console.EmailBackend",
    },
}

# Sesión en cookie HttpOnly. SameSite=Lax permite volver desde Google con la
# sesión intacta. En local no hay HTTPS, así que las cookies son "Secure" solo
# en producción (ver arriba).
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # 14 días

# --- Correos autorizados -----------------------------------------------------
# Se comparan sin distinguir mayúsculas. Lista vacía = nadie puede ingresar.
ALLOWED_EMAILS = frozenset(email.lower() for email in env_list("ALLOWED_EMAILS"))

# --- django-allauth ----------------------------------------------------------
HEADLESS_ONLY = True
HEADLESS_CLIENTS = ("browser",)
HEADLESS_FRONTEND_URLS = {
    # Si se pierde el estado del flujo con Google, se vuelve a la pantalla de
    # ingreso con el parámetro ?error=...
    "socialaccount_login_error": "/ingreso",
}

SOCIALACCOUNT_ONLY = True
SOCIALACCOUNT_ADAPTER = "accounts.adapters.AllowedEmailSocialAccountAdapter"
SOCIALACCOUNT_AUTO_SIGNUP = True
SOCIALACCOUNT_EMAIL_AUTHENTICATION = False
SOCIALACCOUNT_STORE_TOKENS = False
SOCIALACCOUNT_PROVIDERS = {
    "google": {
        "APP": {
            "client_id": os.environ.get("GOOGLE_CLIENT_ID", ""),
            "secret": os.environ.get("GOOGLE_CLIENT_SECRET", ""),
            "key": "",
        },
        "SCOPE": ["openid", "email", "profile"],
        "AUTH_PARAMS": {"prompt": "select_account"},
        "OAUTH_PKCE_ENABLED": True,
    },
}

ACCOUNT_EMAIL_VERIFICATION = "none"  # Google ya verifica el correo.
ACCOUNT_LOGIN_METHODS = {"email"}
ACCOUNT_SIGNUP_FIELDS = ["email*"]

# --- Google Maps Platform ---------------------------------------------------
# Key restringida a Geocoding API y Routes API. Vacía = la aplicación sigue
# funcionando y las direcciones quedan con ubicación pendiente.
GOOGLE_MAPS_API_KEY = os.environ.get("GOOGLE_MAPS_API_KEY", "")

# --- Django REST Framework ---------------------------------------------------
REST_FRAMEWORK = {
    # Sin sesión -> 401; con sesión pero sin autorización -> 403.
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.authentication.SessionAuthentication",
    ],
    # Todo endpoint queda protegido por defecto: sesión válida y correo en la
    # lista de autorizados.
    "DEFAULT_PERMISSION_CLASSES": [
        "accounts.permissions.IsAllowedUser",
    ],
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
}
