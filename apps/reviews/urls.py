"""
URL configuration for the reviews app.
"""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

app_name = "reviews"

router = DefaultRouter()
router.register(r"", views.ReviewViewSet, basename="review")

urlpatterns = [
    path("product/<uuid:product_id>/rating/", views.ProductRatingView.as_view(), name="product-rating"),
    path("", include(router.urls)),
]
