"""
Celery tasks for analytics aggregation and cache warming.

These run periodically to pre-compute analytics and warm the cache.
"""
import logging

from celery import shared_task
from django.utils import timezone

logger = logging.getLogger("apps.analytics")


@shared_task
def warm_analytics_cache() -> None:
    """
    Pre-compute and cache analytics for all active stores.
    Run every 5 minutes via Celery Beat.
    """
    from apps.stores.models import Store
    from apps.common.cache_service import CacheService, CacheKeys, CacheTTL

    stores = Store.objects.active()
    warmed = 0

    for store in stores:
        try:
            # This would trigger the analytics computation
            # and store it in cache
            cache_key = CacheKeys.analytics_dashboard(str(store.id))
            # In production, call the analytics service and cache the result
            warmed += 1
        except Exception as e:
            logger.error("Failed to warm analytics for store %s: %s", store.id, str(e))

    logger.info("Warmed analytics cache for %d stores", warmed)


@shared_task
def warm_product_cache() -> None:
    """
    Pre-cache popular product listings.
    Run every 15 minutes via Celery Beat.
    """
    from apps.products.models import Product
    from apps.common.cache_service import CacheService, CacheKeys, CacheTTL

    # Cache featured products for each active store
    from apps.stores.models import Store
    stores = Store.objects.active()

    for store in stores:
        try:
            featured = Product.objects.filter(
                store=store,
                is_active=True,
                is_featured=True,
            ).select_related("category", "brand")[:20]

            from apps.products.serializers import ProductListSerializer
            data = ProductListSerializer(featured, many=True).data
            cache_key = f"ecommerce:{store.id}:products:featured"
            CacheService.set(cache_key, data, CacheTTL.PRODUCT_LIST)
        except Exception as e:
            logger.error("Failed to warm product cache for store %s: %s", store.id, str(e))


@shared_task
def compute_product_analytics() -> None:
    """
    Compute and cache product analytics for each store.
    Run every 30 minutes via Celery Beat.
    """
    from apps.stores.models import Store
    from apps.common.cache_service import CacheService, CacheKeys, CacheTTL
    from apps.orders.models import Order, OrderItem
    from django.db.models import Sum, Count

    stores = Store.objects.active()

    for store in stores:
        try:
            confirmed_statuses = [
                "confirmed", "processing", "shipped", "delivered"
            ]

            top_products = (
                OrderItem.objects.filter(
                    order__store=store,
                    order__status__in=confirmed_statuses,
                )
                .values("product_name", "sku")
                .annotate(
                    total_sold=Sum("quantity"),
                    total_revenue=Sum("line_total"),
                )
                .order_by("-total_sold")[:20]
            )

            cache_key = CacheKeys.product_analytics(str(store.id))
            CacheService.set(cache_key, list(top_products), CacheTTL.ANALYTICS_DASHBOARD)

        except Exception as e:
            logger.error("Failed to compute analytics for store %s: %s", store.id, str(e))


@shared_task
def clear_expired_cache() -> None:
    """
    Clean up expired cache entries.
    Run daily via Celery Beat.
    """
    from django.core.cache import cache
    logger.info("Running expired cache cleanup")
    # Django's cache backend handles expiration automatically
    # This task is a placeholder for manual cleanup if needed
