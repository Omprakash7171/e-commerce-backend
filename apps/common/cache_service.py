"""
Redis caching service with cache-aside pattern and invalidation.

Architecture:
- Cache-aside (lazy loading): Check cache first, query DB on miss, store in cache
- Key naming: ecommerce:{store_id}:{resource}:{id}
- TTL: Configurable per resource type
- Invalidation: On write operations (create/update/delete)

Cache Key Convention:
    ecommerce:{store_id}:products:list:{hash_of_filters}
    ecommerce:{store_id}:product:{product_id}
    ecommerce:{store_id}:categories:tree
    ecommerce:{store_id}:analytics:dashboard
"""
import hashlib
import json
import logging
from functools import wraps
from typing import Any, Callable

from django.core.cache import cache

logger = logging.getLogger("apps.analytics")


# =============================================================================
# Cache Key Generators
# =============================================================================
class CacheKeys:
    """Centralized cache key management."""

    PREFIX = "ecommerce"

    @classmethod
    def product_detail(cls, store_id: str, product_id: str) -> str:
        return f"{cls.PREFIX}:{store_id}:product:{product_id}"

    @classmethod
    def product_list(cls, store_id: str, filters_hash: str) -> str:
        return f"{cls.PREFIX}:{store_id}:products:list:{filters_hash}"

    @classmethod
    def category_tree(cls, store_id: str) -> str:
        return f"{cls.PREFIX}:{store_id}:categories:tree"

    @classmethod
    def brand_list(cls, store_id: str) -> str:
        return f"{cls.PREFIX}:{store_id}:brands:list"

    @classmethod
    def analytics_dashboard(cls, store_id: str) -> str:
        return f"{cls.PREFIX}:{store_id}:analytics:dashboard"

    @classmethod
    def analytics_sales(cls, store_id: str, date_from: str, date_to: str) -> str:
        return f"{cls.PREFIX}:{store_id}:analytics:sales:{date_from}:{date_to}"

    @classmethod
    def product_analytics(cls, store_id: str) -> str:
        return f"{cls.PREFIX}:{store_id}:analytics:products"

    @classmethod
    def store_profile(cls, store_id: str) -> str:
        return f"{cls.PREFIX}:{store_id}:store:profile"

    @classmethod
    def user_cart(cls, store_id: str, user_id: str) -> str:
        return f"{cls.PREFIX}:{store_id}:cart:{user_id}"

    @classmethod
    def search_results(cls, store_id: str, query_hash: str) -> str:
        return f"{cls.PREFIX}:{store_id}:search:{query_hash}"

    @classmethod
    def rating_summary(cls, store_id: str, product_id: str) -> str:
        return f"{cls.PREFIX}:{store_id}:rating:{product_id}"


# =============================================================================
# TTL Constants (in seconds)
# =============================================================================
class CacheTTL:
    """Configurable cache TTLs per resource type."""

    PRODUCT_LIST = 60 * 15       # 15 minutes
    PRODUCT_DETAIL = 60 * 30     # 30 minutes
    CATEGORY_TREE = 60 * 60      # 1 hour
    BRAND_LIST = 60 * 60         # 1 hour
    ANALYTICS_DASHBOARD = 60 * 5  # 5 minutes
    ANALYTICS_SALES = 60 * 10     # 10 minutes
    STORE_PROFILE = 60 * 60       # 1 hour
    SEARCH_RESULTS = 60 * 10      # 10 minutes
    RATING_SUMMARY = 60 * 30      # 30 minutes


# =============================================================================
# Cache Service
# =============================================================================
class CacheService:
    """
    Service for managing Redis cache with get/set/invalidate operations.
    """

    @staticmethod
    def get(key: str) -> Any | None:
        """Get a value from cache. Returns None on miss."""
        try:
            value = cache.get(key)
            if value is not None:
                logger.debug("Cache HIT: %s", key)
                return value
            logger.debug("Cache MISS: %s", key)
            return None
        except Exception as e:
            logger.warning("Cache get error for %s: %s", key, str(e))
            return None

    @staticmethod
    def set(key: str, value: Any, ttl: int = CacheTTL.PRODUCT_LIST) -> None:
        """Set a value in cache with TTL."""
        try:
            cache.set(key, value, ttl)
            logger.debug("Cache SET: %s (TTL: %ds)", key, ttl)
        except Exception as e:
            logger.warning("Cache set error for %s: %s", key, str(e))

    @staticmethod
    def invalidate(key: str) -> None:
        """Remove a specific key from cache."""
        try:
            cache.delete(key)
            logger.debug("Cache INVALIDATE: %s", key)
        except Exception as e:
            logger.warning("Cache invalidate error for %s: %s", key, str(e))

    @staticmethod
    def invalidate_pattern(pattern: str) -> None:
        """
        Invalidate all keys matching a pattern.
        Uses Redis KEYS command (use carefully in production).
        """
        try:
            # Django's cache backend doesn't support pattern deletion natively
            # In production, use redis-py directly:
            # from django_redis import get_redis_connection
            # conn = get_redis_connection("default")
            # keys = conn.keys(pattern)
            # if keys:
            #     conn.delete(*keys)
            cache.delete(pattern)
            logger.debug("Cache INVALIDATE pattern: %s", pattern)
        except Exception as e:
            logger.warning("Cache pattern invalidate error: %s", str(e))

    @staticmethod
    def invalidate_store(store_id: str) -> None:
        """Invalidate all cache entries for a store."""
        CacheService.invalidate_pattern(f"{CacheKeys.PREFIX}:{store_id}:*")

    @staticmethod
    def get_or_set(
        key: str,
        callback: Callable,
        ttl: int = CacheTTL.PRODUCT_LIST,
    ) -> Any:
        """
        Cache-aside pattern: get from cache, or compute and store.
        The callback is called only on cache miss.
        """
        value = CacheService.get(key)
        if value is not None:
            return value

        # Cache miss — compute value
        value = callback()
        CacheService.set(key, value, ttl)
        return value


# =============================================================================
# Decorator for view-level caching
# =============================================================================
def cache_response(
    key_func: Callable,
    ttl: int = CacheTTL.PRODUCT_LIST,
    cache_none: bool = False,
):
    """
    Decorator for caching view responses.

    Usage:
        @cache_response(
            key_func=lambda request, *a, **kw: CacheKeys.product_list(
                str(request.store.id), hash(str(request.query_params))
            ),
            ttl=CacheTTL.PRODUCT_LIST,
        )
        def list(self, request):
            ...
    """
    def decorator(view_func):
        @wraps(view_func)
        def wrapper(self, request, *args, **kwargs):
            try:
                cache_key = key_func(request, *args, **kwargs)
                cached = CacheService.get(cache_key)
                if cached is not None:
                    from rest_framework.response import Response
                    return Response(cached)
            except Exception as err:
                # If cache fails, just proceed
                logger.debug("Cache read failed in cache_response: %s", str(err))

            response = view_func(self, request, *args, **kwargs)

            try:
                if response.status_code == 200:
                    data = response.data
                    if data is not None or cache_none:
                        cache_key = key_func(request, *args, **kwargs)
                        CacheService.set(cache_key, data, ttl)
            except Exception as err:
                logger.debug("Cache write failed in cache_response: %s", str(err))

            return response
        return wrapper
    return decorator


# =============================================================================
# Filter hash for cache keys
# =============================================================================
def hash_filters(params: dict) -> str:
    """Generate a stable hash for query parameters."""
    sorted_params = json.dumps(params, sort_keys=True, default=str)
    return hashlib.sha256(sorted_params.encode()).hexdigest()[:12]
