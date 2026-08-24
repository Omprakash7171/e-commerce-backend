"""
API v1 URL configuration.
All app URLs are versioned here.
"""
from django.urls import include, path

urlpatterns = [
    path("auth/", include("apps.users.urls_auth")),
    path("users/", include("apps.users.urls")),
    path("stores/", include("apps.stores.urls")),
    path("products/", include("apps.products.urls")),
    path("", include("apps.cart.urls")),
    path("orders/", include("apps.orders.urls")),
    path("reviews/", include("apps.reviews.urls")),
    path("upload/", include("apps.common.urls")),
    path("analytics/", include("apps.analytics.urls")),
    path("search/", include("apps.common.search_urls")),
]
