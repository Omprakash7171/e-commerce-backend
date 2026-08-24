"""
URL configuration for the cart and wishlist app.
"""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

app_name = "cart"

router = DefaultRouter()
router.register(r"cart", views.CartViewSet, basename="cart")
router.register(r"wishlist", views.WishlistViewSet, basename="wishlist")

urlpatterns = [
    path(
        "<uuid:store_pk>/move-to-cart/",
        views.MoveToCartView.as_view(),
        name="move-to-cart",
    ),
    path("", include(router.urls)),
]
