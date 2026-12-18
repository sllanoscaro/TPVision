import pytest

# El navegador siempre llega a Django a través del proxy de Vite, que conserva
# el encabezado Host del origen http://localhost:5173.
FRONTEND_HOST = "localhost:5173"


@pytest.fixture
def google_app(settings):
    settings.SOCIALACCOUNT_PROVIDERS = {
        "google": {
            "APP": {"client_id": "test-client-id", "secret": "test-secret", "key": ""},
            "SCOPE": ["openid", "email", "profile"],
            "OAUTH_PKCE_ENABLED": True,
        }
    }
    return settings.SOCIALACCOUNT_PROVIDERS["google"]["APP"]


@pytest.fixture
def allowed_emails(settings):
    """Permite fijar ALLOWED_EMAILS en cada prueba: allowed_emails("a@b.cl")."""

    def _set(*emails: str):
        settings.ALLOWED_EMAILS = frozenset(e.lower() for e in emails)

    return _set
