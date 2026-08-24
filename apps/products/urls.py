"""
URL configuration for the products app.
Uses nested routing for product-scoped resources (variants, images, inventory).
"""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

app_name = "products"

router = DefaultRouter()
router.register(r"categories", views.CategoryViewSet, basename="category")
router.register(r"brands", views.BrandViewSet, basename="brand")
router.register(r"", views.ProductViewSet, basename="product")

variant_router = DefaultRouter()
variant_router.register(r"", views.ProductVariantViewSet, basename="product-variant")

image_router = DefaultRouter()
image_router.register(r"", views.ProductImageViewSet, basename="product-image")

inventory_router = DefaultRouter()
inventory_router.register(r"", views.InventoryViewSet, basename="inventory")

urlpatterns = [
    # Nested under product
    path(
        "<uuid:product_pk>/variants/",
        include(variant_router.urls),
    ),
    path(
        "<uuid:product_pk>/images/",
        include(image_router.urls),
    ),
    # Nested under variant
    path(
        "variants/<uuid:variant_pk>/inventory/",
        include(inventory_router.urls),
    ),
    # Main routes (categories, brands, products)
    path("", include(router.urls)),
]
