"""
URL configuration for the stores app.
Uses nested routing for store-scoped resources.
"""
from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import views

app_name = "stores"

router = DefaultRouter()
router.register(r"", views.StoreViewSet, basename="store")

# Nested routers for store-scoped resources
member_router = DefaultRouter()
member_router.register(r"", views.StoreMemberViewSet, basename="store-member")

config_router = DefaultRouter()
config_router.register(r"", views.StoreConfigViewSet, basename="store-config")

urlpatterns = [
    # My stores
    path("my-stores/", views.MyStoresView.as_view(), name="my-stores"),
    # Public endpoints (no auth needed)
    path("public/", views.StorePublicListView.as_view(), name="store-public-list"),
    path("public/<slug:slug>/", views.StorePublicDetailView.as_view(), name="store-public-detail"),
    # Nested resources under a store
    path(
        "<uuid:store_pk>/members/",
        include(member_router.urls),
    ),
    path(
        "<uuid:store_pk>/config/",
        include(config_router.urls),
    ),
    # Store CRUD (handled by main router)
    path("", include(router.urls)),
]
