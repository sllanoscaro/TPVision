from django.urls import path

from . import views

urlpatterns = [
    path("inventory/stock/", views.StockView.as_view(), name="inventory-stock"),
    path("inventory/shipments/", views.ShipmentCreateView.as_view(), name="inventory-shipments"),
    path("inventory/shipments/<int:pk>/void/", views.ShipmentVoidView.as_view(), name="inventory-shipment-void"),
    path("inventory/adjustments/", views.AdjustmentCreateView.as_view(), name="inventory-adjustments"),
    path(
        "inventory/adjustments/<int:pk>/void/", views.AdjustmentVoidView.as_view(), name="inventory-adjustment-void"
    ),
    path("inventory/movements/", views.MovementsView.as_view(), name="inventory-movements"),
]
