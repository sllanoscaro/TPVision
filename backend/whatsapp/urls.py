from django.urls import path

from .api import BroadcastListView, BroadcastPreviewView, ContactView, OrderNotificationsView
from .public_api import AnotherOrderFormView, OrderFormView

urlpatterns = [
    path("settings/whatsapp-contact/", ContactView.as_view(), name="whatsapp-contact"),
    path("orders/<int:pk>/notifications/", OrderNotificationsView.as_view(), name="order-notifications"),
    path("whatsapp/broadcasts/", BroadcastListView.as_view(), name="whatsapp-broadcasts"),
    path("whatsapp/broadcasts/preview/", BroadcastPreviewView.as_view(), name="whatsapp-broadcast-preview"),
    # Públicas: las protege el token del enlace, no la sesión.
    path("order-form/", OrderFormView.as_view(), name="order-form"),
    path("order-form/another/", AnotherOrderFormView.as_view(), name="order-form-another"),
]
