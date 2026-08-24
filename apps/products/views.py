"""
Views for the product catalog.
All views are tenant-scoped via TenantViewSet or manual filtering.
"""
from django.db.models import Count, Max, Min, Q
from django.db import transaction
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser

from apps.stores.base import TenantViewSet
from apps.stores.permissions import IsStoreStaffOrAbove, IsStoreManagerOrAbove

from .models import Brand, Category, Inventory, Product, ProductImage, ProductVariant
from .serializers import (
    BrandDetailSerializer,
    BrandListSerializer,
    CategoryCreateSerializer,
    CategoryDetailSerializer,
    CategoryListSerializer,
    InventorySerializer,
    InventoryUpdateSerializer,
    ProductCreateSerializer,
    ProductDetailSerializer,
    ProductImageSerializer,
    ProductListSerializer,
    ProductVariantCreateSerializer,
    ProductVariantDetailSerializer,
    ProductVariantListSerializer,
)


# =============================================================================
# Category ViewSet
# =============================================================================
class CategoryViewSet(TenantViewSet):
    """
    CRUD for store categories.
    Tree structure: nested children in detail, flat list with parent FK in list.
    """

    def get_serializer_class(self):
        if self.action == "create":
            return CategoryCreateSerializer
        if self.action == "list":
            return CategoryListSerializer
        return CategoryDetailSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.IsAuthenticated()]
        return [IsStoreStaffOrAbove()]

    def get_queryset(self):
        qs = Category.objects.filter(store=self.request.store)
        # For list view, get top-level categories (no parent)
        if self.action == "list":
            qs = qs.filter(parent__isnull=True).annotate(
                children_count=Count("children", filter=Q(children__is_active=True)),
                product_count=Count("products", filter=Q(products__is_active=True)),
            )
        return qs

    def perform_create(self, serializer):
        serializer.save(store=self.request.store)

    @action(detail=False, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def tree(self, request):
        """Return full category tree for the store."""
        root_categories = Category.objects.filter(
            store=request.store,
            parent__isnull=True,
            is_active=True,
        ).annotate(
            product_count=Count("products", filter=Q(products__is_active=True))
        )
        serializer = CategoryDetailSerializer(root_categories, many=True)
        return Response(serializer.data)


# =============================================================================
# Brand ViewSet
# =============================================================================
class BrandViewSet(TenantViewSet):
    """CRUD for store brands."""

    def get_serializer_class(self):
        if self.action == "list":
            return BrandListSerializer
        return BrandDetailSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.IsAuthenticated()]
        return [IsStoreStaffOrAbove()]

    def get_queryset(self):
        return Brand.objects.filter(store=self.request.store).annotate(
            product_count=Count("products", filter=Q(products__is_active=True))
        )

    def perform_create(self, serializer):
        serializer.save(store=self.request.store)


# =============================================================================
# Product ViewSet
# =============================================================================
class ProductViewSet(TenantViewSet):
    """
    Full CRUD for products with search, filtering, and sorting.

    Supported query params:
    - search: name, description, SKU
    - category: category UUID
    - brand: brand UUID
    - min_price, max_price: price range
    - is_featured: boolean
    - ordering: name, price, created_at, -name, -price, -created_at
    """

    def get_serializer_class(self):
        if self.action == "create":
            return ProductCreateSerializer
        if self.action == "list":
            return ProductListSerializer
        return ProductDetailSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.IsAuthenticated()]
        return [IsStoreStaffOrAbove()]

    def get_queryset(self):
        qs = Product.objects.filter(store=self.request.store).select_related(
            "category", "brand"
        ).prefetch_related("variants", "images")

        # Search
        search = self.request.query_params.get("search")
        if search:
            qs = qs.filter(
                Q(name__icontains=search)
                | Q(description__icontains=search)
                | Q(sku__icontains=search)
                | Q(tags__contains=[search])
            )

        # Filtering
        category = self.request.query_params.get("category")
        if category:
            qs = qs.filter(category_id=category)

        brand = self.request.query_params.get("brand")
        if brand:
            qs = qs.filter(brand_id=brand)

        min_price = self.request.query_params.get("min_price")
        if min_price:
            qs = qs.filter(price__gte=min_price)

        max_price = self.request.query_params.get("max_price")
        if max_price:
            qs = qs.filter(price__lte=max_price)

        is_featured = self.request.query_params.get("is_featured")
        if is_featured is not None:
            qs = qs.filter(is_featured=is_featured.lower() == "true")

        product_type = self.request.query_params.get("product_type")
        if product_type:
            qs = qs.filter(product_type=product_type)

        # Sorting
        ordering = self.request.query_params.get("ordering", "-created_at")
        allowed_orderings = [
            "name", "-name", "price", "-price",
            "created_at", "-created_at", "updated_at", "-updated_at",
        ]
        if ordering in allowed_orderings:
            qs = qs.order_by(ordering)

        return qs

    def perform_create(self, serializer):
        serializer.save(store=self.request.store)

    @action(detail=True, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def variants(self, request, pk=None):
        """List all variants for a specific product."""
        product = self.get_object()
        variants = product.variants.prefetch_related("inventory").filter(is_active=True)
        serializer = ProductVariantListSerializer(variants, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=["post"], permission_classes=[IsStoreStaffOrAbove])
    def add_variant(self, request, pk=None):
        """Add a variant to a product."""
        product = self.get_object()
        serializer = ProductVariantCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        variant = serializer.save(product=product)
        return Response(
            ProductVariantDetailSerializer(variant).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["get"], permission_classes=[permissions.IsAuthenticated])
    def images(self, request, pk=None):
        """List all images for a product."""
        product = self.get_object()
        images = product.images.all()
        serializer = ProductImageSerializer(images, many=True)
        return Response(serializer.data)


# =============================================================================
# Product Variant ViewSet (nested under product)
# =============================================================================
class ProductVariantViewSet(TenantViewSet):
    """
    CRUD for product variants.
    Typically nested under a product, but can also be accessed globally.
    """

    def get_serializer_class(self):
        if self.action == "create":
            return ProductVariantCreateSerializer
        if self.action == "list":
            return ProductVariantListSerializer
        return ProductVariantDetailSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.IsAuthenticated()]
        return [IsStoreStaffOrAbove()]

    def get_queryset(self):
        product_pk = self.kwargs.get("product_pk")
        if product_pk:
            return ProductVariant.objects.filter(
                product_id=product_pk,
                product__store=self.request.store,
            ).select_related("inventory")
        # Global variant list (for the store)
        return ProductVariant.objects.filter(
            product__store=self.request.store,
        ).select_related("product", "inventory")

    def perform_create(self, serializer):
        product_pk = self.kwargs.get("product_pk")
        if product_pk:
            serializer.save(product_id=product_pk)
        else:
            serializer.save()


# =============================================================================
# Product Image ViewSet
# =============================================================================
class ProductImageViewSet(TenantViewSet):
    """Manage images for a product."""

    serializer_class = ProductImageSerializer
    parser_classes = [MultiPartParser, FormParser]

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.IsAuthenticated()]
        return [IsStoreStaffOrAbove()]

    def get_queryset(self):
        product_pk = self.kwargs.get("product_pk")
        return ProductImage.objects.filter(
            product_id=product_pk,
            product__store=self.request.store,
        )

    def perform_create(self, serializer):
        product_pk = self.kwargs.get("product_pk")
        serializer.save(product_id=product_pk)

    @action(detail=True, methods=["post"], permission_classes=[IsStoreStaffOrAbove])
    def set_primary(self, request, product_pk=None, pk=None):
        """Set an image as the primary image."""
        image = self.get_object()
        # Reset all other primary images
        ProductImage.objects.filter(
            product_id=product_pk, is_primary=True
        ).update(is_primary=False)
        image.is_primary = True
        image.save(update_fields=["is_primary"])
        return Response({"success": True, "message": "Primary image updated."})


# =============================================================================
# Inventory ViewSet
# =============================================================================
class InventoryViewSet(TenantViewSet):
    """
    Manage inventory for product variants.
    Supports stock adjustments (add, deduct, reserve, release).
    """

    serializer_class = InventorySerializer

    def get_permissions(self):
        return [IsStoreManagerOrAbove()]

    def get_queryset(self):
        variant_pk = self.kwargs.get("variant_pk")
        if variant_pk:
            return Inventory.objects.filter(
                variant_id=variant_pk,
                variant__product__store=self.request.store,
            )
        # All inventory for the store
        return Inventory.objects.filter(
            variant__product__store=self.request.store,
        ).select_related("variant", "variant__product")

    @action(detail=True, methods=["post"])
    def adjust(self, request, variant_pk=None, pk=None):
        """Adjust stock quantity (positive to add, negative to deduct)."""
        inventory = self.get_object()
        serializer = InventoryUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        qty = serializer.validated_data["quantity"]

        action_type = request.data.get("action", "add")
        if action_type == "add":
            inventory.quantity += qty
            inventory.save(update_fields=["quantity", "updated_at"])
        elif action_type == "deduct":
            if not inventory.deduct(qty):
                return Response(
                    {"success": False, "error": {"code": "insufficient_stock", "message": "Not enough stock."}},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        elif action_type == "reserve":
            if not inventory.reserve(qty):
                return Response(
                    {"success": False, "error": {"code": "insufficient_stock", "message": "Not enough stock to reserve."}},
                    status=status.HTTP_400_BAD_REQUEST,
                )
        elif action_type == "release":
            inventory.release(qty)

        return Response(InventorySerializer(inventory).data)

    @action(detail=True, methods=["post"])
    def restock(self, request, variant_pk=None, pk=None):
        """Record a restock event."""
        inventory = self.get_object()
        serializer = InventoryUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        qty = serializer.validated_data["quantity"]

        inventory.restock(qty)
        return Response(InventorySerializer(inventory).data)


# =============================================================================
# Public Product Views (for marketplace / storefront)
# =============================================================================
class PublicProductListView(generics.ListAPIView):
    """
    Public product listing. No auth required.
    Shows only active products from verified stores.
    """
    serializer_class = ProductListSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        qs = Product.objects.filter(
            is_active=True,
            store__is_active=True,
            store__is_verified=True,
        ).select_related("category", "brand").prefetch_related("variants", "images")

        search = self.request.query_params.get("search")
        if search:
            qs = qs.filter(
                Q(name__icontains=search) | Q(description__icontains=search)
            )

        category = self.request.query_params.get("category")
        if category:
            qs = qs.filter(category_id=category)

        brand = self.request.query_params.get("brand")
        if brand:
            qs = qs.filter(brand_id=brand)

        ordering = self.request.query_params.get("ordering", "-created_at")
        allowed = ["name", "-name", "price", "-price", "created_at", "-created_at"]
        if ordering in allowed:
            qs = qs.order_by(ordering)

        return qs


class PublicProductDetailView(generics.RetrieveAPIView):
    """Public product detail."""
    serializer_class = ProductDetailSerializer
    permission_classes = [permissions.AllowAny]
    lookup_field = "slug"

    def get_queryset(self):
        return Product.objects.filter(
            is_active=True,
            store__is_active=True,
            store__is_verified=True,
        ).select_related("category", "brand").prefetch_related("variants", "images")
