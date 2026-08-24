"""
Search API view with caching.
"""
from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.common.search_service import SearchService


class ProductSearchView(APIView):
    """
    Advanced product search with faceted filtering.

    Query params:
    - q: Search query
    - category: Category UUID
    - brand: Brand UUID
    - min_price: Minimum price
    - max_price: Maximum price
    - min_rating: Minimum rating
    - in_stock: true/false
    - featured: true/false
    - product_type: physical/digital/service
    - tags: comma-separated tags
    - ordering: name, -name, price, -price, created_at, -created_at, rating, -rating
    - page: Page number
    - page_size: Results per page (default 20)
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request, store_pk=None):
        store = request.store

        if not store:
            return Response(
                {"success": False, "error": {"code": "no_store", "message": "Store context required."}},
                status=400,
            )

        # Parse query params
        params = request.query_params

        tags = None
        if params.get("tags"):
            tags = [t.strip() for t in params["tags"].split(",")]

        in_stock = params.get("in_stock", "").lower() == "true"
        featured = params.get("featured")
        if featured is not None:
            featured = featured.lower() == "true"

        page = int(params.get("page", 1))
        page_size = min(int(params.get("page_size", 20)), 100)  # Max 100 per page

        result = SearchService.search_products(
            store=store,
            query=params.get("q", ""),
            category_id=params.get("category"),
            brand_id=params.get("brand"),
            min_price=float(params["min_price"]) if params.get("min_price") else None,
            max_price=float(params["max_price"]) if params.get("max_price") else None,
            min_rating=float(params["min_rating"]) if params.get("min_rating") else None,
            in_stock_only=in_stock,
            is_featured=featured,
            product_type=params.get("product_type"),
            tags=tags,
            ordering=params.get("ordering", "-created_at"),
            page=page,
            page_size=page_size,
        )

        return Response({"success": True, "data": result})


class SearchSuggestionsView(APIView):
    """
    Autocomplete suggestions for search.
    Returns product, category, and brand name matches.
    """
    permission_classes = [permissions.AllowAny]

    def get(self, request, store_pk=None):
        store = request.store
        query = request.query_params.get("q", "")
        limit = min(int(request.query_params.get("limit", 5)), 10)

        suggestions = SearchService.get_suggestions(store, query, limit)

        return Response({"success": True, "data": suggestions})
