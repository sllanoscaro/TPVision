from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import DispatchSettingsView, RouteViewSet, VehicleViewSet

router = SimpleRouter()
router.register("vehicles", VehicleViewSet, basename="vehicle")
router.register("routes", RouteViewSet, basename="route")

urlpatterns = [
    path("settings/dispatch/", DispatchSettingsView.as_view(), name="dispatch-settings"),
    *router.urls,
]
