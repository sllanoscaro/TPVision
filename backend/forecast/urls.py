from django.urls import path

from . import views

urlpatterns = [
    path("forecast/", views.ForecastView.as_view(), name="forecast"),
]
