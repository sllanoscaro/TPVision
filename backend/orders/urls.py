from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import DeliveryFeeView, OrderViewSet

router = SimpleRouter()
router.register("orders", OrderViewSet, basename="order")

urlpatterns = [
    path("settings/delivery-fee/", DeliveryFeeView.as_view(), name="delivery-fee"),
    *router.urls,
]
