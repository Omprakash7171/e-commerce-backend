"""
Tenant resolution middleware.

Resolves the current store (tenant) from:
1. X-Tenant-ID header (preferred for API-first)
2. Store slug in URL (e.g., /api/v1/stores/{slug}/)
3. Subdomain (future: my-store.ecommerce.com)

Sets `request.store` and `request.tenant_id` for downstream use.
"""
import logging
from typing import Callable

from django.http import HttpRequest, HttpResponse
from django.utils.deprecation import MiddlewareMixin

from .models import Store

logger = logging.getLogger("apps.stores")


class TenantMiddleware(MiddlewareMixin):
    """
    Resolves the current tenant (Store) from the request.

    Tenant resolution priority:
    1. X-Tenant-ID header
    2. Store slug from URL kwargs
    3. Domain matching

    Sets on request:
    - request.store: The Store instance (or None)
    - request.tenant_id: The store's UUID (or None)
    """

    # Paths that don't need tenant resolution
    TENANT_EXEMPT_PATHS = (
        "/api/v1/auth/",
        "/api/schema/",
        "/api/docs/",
        "/admin/",
        "/__debug__/",
    )

    def process_request(self, request: HttpRequest) -> HttpResponse | None:
        request.store = None
        request.tenant_id = None

        # Skip tenant resolution for exempt paths
        if any(request.path.startswith(path) for path in self.TENANT_EXEMPT_PATHS):
            return None

        store = self._resolve_store(request)

        if store:
            request.store = store
            request.tenant_id = store.id
            logger.debug("Tenant resolved: %s (%s)", store.name, store.id)
        else:
            logger.debug("No tenant resolved for %s", request.path)

        return None

    def _resolve_store(self, request: HttpRequest) -> Store | None:
        """Try each resolution method in priority order."""

        # 1. X-Tenant-ID header
        tenant_id = request.META.get("HTTP_X_TENANT_ID")
        if tenant_id:
            try:
                return Store.objects.get(id=tenant_id, is_active=True)
            except (Store.DoesNotExist, ValueError):
                logger.warning("Invalid tenant ID in header: %s", tenant_id)
                return None

        # 2. Store slug from URL kwargs
        store_slug = request.resolver_match.kwargs.get("store_slug") if request.resolver_match else None
        if store_slug:
            try:
                return Store.objects.get(slug=store_slug, is_active=True)
            except Store.DoesNotExist:
                logger.warning("Store not found for slug: %s", store_slug)
                return None

        # 3. Domain matching
        host = request.get_host().split(":")[0]
        if host and "." in host:
            try:
                return Store.objects.get(domain=host, is_active=True)
            except Store.DoesNotExist:
                pass

        return None


class StoreContextMiddleware(MiddlewareMixin):
    """
    Lightweight middleware that ensures request.store is always available.
    Use AFTER TenantMiddleware.
    """

    def process_view(self, request: HttpRequest, view_func, view_args, view_kwargs) -> None:
        # Attach the store to the view class for easy access in views
        if hasattr(request, "store") and request.store:
            view_kwargs["store"] = request.store
