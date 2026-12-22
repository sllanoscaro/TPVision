from django.urls import path

from .api import ContactView, OrderNotificationsView

urlpatterns = [
    path("settings/whatsapp-contact/", ContactView.as_view(), name="whatsapp-contact"),
    path("orders/<int:pk>/notifications/", OrderNotificationsView.as_view(), name="order-notifications"),
]
