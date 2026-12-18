from django.urls import path

from .views import PreviewView

urlpatterns = [
    path("geo/preview/", PreviewView.as_view(), name="geo-preview"),
]
