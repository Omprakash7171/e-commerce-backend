"""
Search service with full-text search and faceted filtering.

Provides:
- Full-text search across product name, description, SKU, tags
- Faceted filtering (category, brand, price range, rating)
- Search suggestions / autocomplete
- Search result caching in Redis

Architecture:
- Uses Django ORM for search (production would use Elasticsearch/Meilisearch)
- Search results are cached with short TTL
- Facets are computed from the filtered result set
"""
import logging
from decimal import Decimal

from django.db.models import Q, Avg, Count, F, Min, Max
from django.core.cache import cache

from apps.products.models import Product, Category, Brand
from apps.reviews.models import Review
from .cache_service import CacheKeys, CacheService, CacheTTL, hash_filters

logger = logging.getLogger("apps.analytics")


class SearchService:
    """
    Centralized search service for products.

    Features:
    - Full-text search (name, description, SKU, tags)
    - Faceted filtering
    - Sorting
    - Pagination
    - Cached results
    """

    @staticmethod
    def search_products(
        store,
        query: str = "",
        category_id: str = None,
        brand_id: str = None,
        min_price: float = None,
        max_price: float = None,
        min_rating: float = None,
        in_stock_only: bool = False,
        is_featured: bool = None,
        product_type: str = None,
        tags: list[str] = None,
        ordering: str = "-created_at",
        page: int = 1,
        page_size: int = 20,
    ) -> dict:
        """
        Search products with filtering, sorting, and pagination.

        Returns:
            {
                "results": [...],
                "facets": {...},
                "pagination": {...},
            }
        """
        store_id = str(store.id)

        # Build cache key from all filters
        filter_params = {
            "q": query,
            "cat": category_id,
            "brand": brand_id,
            "min_p": min_price,
            "max_p": max_price,
            "min_r": min_rating,
            "stock": in_stock_only,
            "feat": is_featured,
            "type": product_type,
            "tags": tags,
            "order": ordering,
            "page": page,
            "size": page_size,
        }
        cache_key = CacheKeys.search_results(store_id, hash_filters(filter_params))

        # Try cache
        cached = CacheService.get(cache_key)
        if cached is not None:
            return cached

        # Build queryset
        qs = Product.objects.filter(
            store=store,
            is_active=True,
        ).select_related("category", "brand").prefetch_related("variants", "images")

        # Full-text search
        if query:
            search_q = (
                Q(name__icontains=query)
                | Q(description__icontains=query)
                | Q(sku__icontains=query)
                | Q(brand__name__icontains=query)
                | Q(category__name__icontains=query)
            )
            # Also search tags (JSON list)
            qs = qs.filter(search_q | Q(tags__contains=[query]))

        # Category filter
        if category_id:
            qs = qs.filter(category_id=category_id)

        # Brand filter
        if brand_id:
            qs = qs.filter(brand_id=brand_id)

        # Price range
        if min_price is not None:
            qs = qs.filter(price__gte=min_price)
        if max_price is not None:
            qs = qs.filter(price__lte=max_price)

        # Featured filter
        if is_featured is not None:
            qs = qs.filter(is_featured=is_featured)

        # Product type
        if product_type:
            qs = qs.filter(product_type=product_type)

        # Tags filter
        if tags:
            for tag in tags:
                qs = qs.filter(tags__contains=[tag])

        # In stock filter
        if in_stock_only:
            qs = qs.filter(variants__inventory__quantity__gt=0)

        # Rating filter
        if min_rating is not None:
            product_ids_with_rating = (
                Review.objects.filter(
                    product__store=store,
                    is_approved=True,
                )
                .values("product_id")
                .annotate(avg_rating=Avg("rating"))
                .filter(avg_rating__gte=min_rating)
                .values_list("product_id", flat=True)
            )
            qs = qs.filter(id__in=product_ids_with_rating)

        # Sorting
        allowed_orderings = {
            "name": "name",
            "-name": "-name",
            "price": "price",
            "-price": "-price",
            "created_at": "created_at",
            "-created_at": "-created_at",
            "rating": "rating",
        }
        if ordering in allowed_orderings:
            if ordering in ("rating", "-rating"):
                # Sort by average rating (requires annotation)
                qs = qs.annotate(
                    avg_rating=Avg("reviews__rating", filter=Q(reviews__is_approved=True))
                )
                qs = qs.order_by(
                    "avg_rating" if ordering == "rating" else "-avg_rating"
                )
            else:
                qs = qs.order_by(allowed_orderings[ordering])

        # Get total count before pagination
        total_count = qs.count()

        # Pagination
        offset = (page - 1) * page_size
        qs = qs[offset:offset + page_size]

        # Serialize results
        from apps.products.serializers import ProductListSerializer
        results = ProductListSerializer(qs, many=True).data

        # Compute facets (from the full filtered set, not paginated)
        facets = SearchService._compute_facets(store, query, category_id, brand_id)

        # Pagination info
        total_pages = (total_count + page_size - 1) // page_size
        pagination = {
            "page": page,
            "page_size": page_size,
            "total_count": total_count,
            "total_pages": total_pages,
            "has_next": page < total_pages,
            "has_previous": page > 1,
        }

        response = {
            "results": results,
            "facets": facets,
            "pagination": pagination,
        }

        # Cache results
        CacheService.set(cache_key, response, CacheTTL.SEARCH_RESULTS)

        return response

    @staticmethod
    def _compute_facets(store, query=None, category_id=None, brand_id=None) -> dict:
        """
        Compute facets (aggregations) for the current search.
        Shows available filter options with counts.
        """
        # Base queryset (same filters as search, minus category/brand)
        qs = Product.objects.filter(store=store, is_active=True)

        if query:
            qs = qs.filter(
                Q(name__icontains=query)
                | Q(description__icontains=query)
                | Q(sku__icontains=query)
            )

        # Category facets
        categories = (
            Category.objects.filter(store=store, is_active=True)
            .annotate(
                product_count=Count(
                    "products",
                    filter=Q(products__is_active=True),
                )
            )
            .filter(product_count__gt=0)
            .values("id", "name", "slug", "product_count")
        )

        # Brand facets
        brands = (
            Brand.objects.filter(store=store, is_active=True)
            .annotate(
                product_count=Count(
                    "products",
                    filter=Q(products__is_active=True),
                )
            )
            .filter(product_count__gt=0)
            .values("id", "name", "slug", "product_count")
        )

        # Price range
        price_stats = qs.aggregate(
            min_price=Min("price"),
            max_price=Max("price"),
        )

        # Rating distribution
        from apps.reviews.models import Review
        rating_dist = (
            Review.objects.filter(
                product__store=store,
                is_approved=True,
            )
            .values("rating")
            .annotate(count=Count("id"))
            .order_by("rating")
        )

        return {
            "categories": list(categories),
            "brands": list(brands),
            "price_range": {
                "min": float(price_stats["min_price"] or 0),
                "max": float(price_stats["max_price"] or 0),
            },
            "rating_distribution": {
                str(item["rating"]): item["count"]
                for item in rating_dist
            },
        }

    @staticmethod
    def get_suggestions(store, query: str, limit: int = 5) -> list[dict]:
        """
        Autocomplete suggestions for search.
        Returns product names and category names matching the query.
        """
        if not query or len(query) < 2:
            return []

        cache_key = f"ecommerce:{store.id}:suggestions:{query.lower()}"
        cached = CacheService.get(cache_key)
        if cached is not None:
            return cached

        # Product name suggestions
        products = Product.objects.filter(
            store=store,
            is_active=True,
            name__icontains=query,
        ).values("id", "name", "slug")[:limit]

        # Category name suggestions
        categories = Category.objects.filter(
            store=store,
            is_active=True,
            name__icontains=query,
        ).values("id", "name", "slug")[:limit]

        # Brand name suggestions
        brands = Brand.objects.filter(
            store=store,
            is_active=True,
            name__icontains=query,
        ).values("id", "name", "slug")[:limit]

        suggestions = (
            [{"type": "product", **p} for p in products]
            + [{"type": "category", **c} for c in categories]
            + [{"type": "brand", **b} for b in brands]
        )

        CacheService.set(cache_key, suggestions, CacheTTL.SEARCH_RESULTS)

        return suggestions[:limit]
