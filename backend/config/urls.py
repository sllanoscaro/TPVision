from django.urls import include, path

urlpatterns = [
    # Con HEADLESS_ONLY solo quedan las rutas del proveedor (inicio y retorno
    # del flujo OAuth con Google), p. ej. /accounts/google/login/callback/.
    path("accounts/", include("allauth.urls")),
    # API headless de allauth para el navegador: /_allauth/browser/v1/...
    path("_allauth/", include("allauth.headless.urls")),
    # API propia. Protegida por defecto (accounts.permissions.IsAllowedUser).
    path("api/", include("accounts.urls")),
    path("api/", include("customers.urls")),
    path("api/", include("products.urls")),
    path("api/", include("orders.urls")),
    path("api/", include("geo.urls")),
    path("api/", include("dispatch.urls")),
    path("api/", include("inventory.urls")),
    path("api/", include("forecast.urls")),
]
