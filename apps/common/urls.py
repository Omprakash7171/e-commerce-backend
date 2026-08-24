"""
URL configuration for common utilities.
"""
from django.urls import path

from . import views

app_name = "common"

urlpatterns = [
    path("", views.ImageUploadView.as_view(), name="image-upload"),
]
