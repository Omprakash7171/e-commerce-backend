"""
Views for Cart and Wishlist.
Cart uses a get-or-create pattern to ensure one cart per user per store.
"""
import logging

from django.db import transaction
from django.db.models import Count, F, Q
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.stores.base import TenantViewSet
from apps.stores.permissions import IsStoreStaffOrAbove

from .models import Cart, CartItem, Wishlist, WishlistItem
from .serializers import (
    AddToCartSerializer,
    AddWishlistItemSerializer,
    CartItemSerializer,
    CartSerializer,
    CartSummarySerializer,
    UpdateCartItemSerializer,
    WishlistItemSerializer,
    WishlistSerializer,
    WishlistSummarySerializer,
)

logger = logging.getLogger("apps.cart")


# =============================================================================
# Cart ViewSet
# =============================================================================
class CartViewSet(TenantViewSet):
    """
    Shopping cart operations.

    - GET /cart/          → Get current cart with items & totals
    - POST /cart/add/     → Add item to cart
    - POST /cart/update/  → Update item quantity
    - POST /cart/remove/  → Remove item from cart
    - DELETE /cart/       → Clear entire cart
    """

    serializer_class = CartSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Cart.objects.filter(
            store=self.request.store,
            user=self.request.user,
        ).prefetch_related(
            "cart_items__variant__product",
            "cart_items__variant__inventory",
        )

    def get_object(self):
        """Get or create the current user's cart for this store."""
        cart, _ = Cart.objects.get_or_create(
            store=self.request.store,
            user=self.request.user,
        )
        return cart

    def list(self, request, *args, **kwargs):
        """Get the current user's cart."""
        cart = self.get_object()
        serializer = CartSerializer(cart)
        return Response(serializer.data)

    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        """Lightweight cart summary (item count + total)."""
        cart = self.get_object()
        serializer = CartSummarySerializer(cart)
        return Response(serializer.data)

    @action(detail=False, methods=["post"], url_path="add")
    def add_item(self, request):
        """Add an item to the cart (or increment quantity if already exists)."""
        serializer = AddToCartSerializer(
            data=request.data,
            context={"store": request.store},
        )
        serializer.is_valid(raise_exception=True)

        variant = serializer.validated_data["variant"]
        quantity = serializer.validated_data["quantity"]

        with transaction.atomic():
            cart = self.get_object()
            cart_item, created = CartItem.objects.get_or_create(
                cart=cart,
                variant=variant,
                defaults={
                    "quantity": quantity,
                    "price_snapshot": variant.price,
                },
            )

            if not created:
                # Item already in cart — increment quantity
                new_qty = cart_item.quantity + quantity
                # Validate stock
                inventory = getattr(variant, "inventory", None)
                if inventory and not inventory.allow_backorder:
                    if inventory.available_quantity < new_qty:
                        return Response(
                            {
                                "success": False,
                                "error": {
                                    "code": "insufficient_stock",
                                    "message": f"Only {inventory.available_quantity} items available.",
                                },
                            },
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                cart_item.quantity = new_qty
                cart_item.save(update_fields=["quantity", "updated_at"])

        return Response(
            CartSerializer(cart).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["post"], url_path="update")
    def update_item(self, request):
        """Update the quantity of a cart item."""
        item_id = request.data.get("item_id")
        if not item_id:
            return Response(
                {"success": False, "error": {"code": "missing_field", "message": "item_id is required."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cart = self.get_object()
        try:
            cart_item = CartItem.objects.get(id=item_id, cart=cart)
        except CartItem.DoesNotExist:
            return Response(
                {"success": False, "error": {"code": "not_found", "message": "Cart item not found."}},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = UpdateCartItemSerializer(
            data=request.data,
            context={"cart_item": cart_item},
        )
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            cart_item.quantity = serializer.validated_data["quantity"]
            cart_item.save(update_fields=["quantity", "updated_at"])

        return Response(CartSerializer(cart).data)

    @action(detail=False, methods=["post"], url_path="remove")
    def remove_item(self, request):
        """Remove an item from the cart."""
        item_id = request.data.get("item_id")
        if not item_id:
            return Response(
                {"success": False, "error": {"code": "missing_field", "message": "item_id is required."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        cart = self.get_object()
        deleted, _ = CartItem.objects.filter(id=item_id, cart=cart).delete()

        if not deleted:
            return Response(
                {"success": False, "error": {"code": "not_found", "message": "Cart item not found."}},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(CartSerializer(cart).data)

    def destroy(self, request, *args, **kwargs):
        """Clear all items from the cart."""
        cart = self.get_object()
        cart.clear()
        return Response(
            {"success": True, "message": "Cart cleared."},
            status=status.HTTP_200_OK,
        )


# =============================================================================
# Wishlist ViewSet
# =============================================================================
class WishlistViewSet(TenantViewSet):
    """
    Wishlist operations.

    - GET  /wishlist/          → Get wishlist with items
    - POST /wishlist/add/      → Add product to wishlist
    - POST /wishlist/remove/   → Remove product from wishlist
    - DELETE /wishlist/        → Clear wishlist
    """

    serializer_class = WishlistSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Wishlist.objects.filter(
            store=self.request.store,
            user=self.request.user,
        ).prefetch_related(
            "items__product__images",
            "items__product__brand",
            "items__product__category",
        )

    def get_object(self):
        wishlist, _ = Wishlist.objects.get_or_create(
            store=self.request.store,
            user=self.request.user,
        )
        return wishlist

    def list(self, request, *args, **kwargs):
        """Get the current user's wishlist."""
        wishlist = self.get_object()
        serializer = WishlistSerializer(wishlist)
        return Response(serializer.data)

    @action(detail=False, methods=["get"], url_path="summary")
    def summary(self, request):
        """Lightweight wishlist summary."""
        wishlist = self.get_object()
        serializer = WishlistSummarySerializer(wishlist)
        return Response(serializer.data)

    @action(detail=False, methods=["post"], url_path="add")
    def add_item(self, request):
        """Add a product to the wishlist."""
        serializer = AddWishlistItemSerializer(
            data=request.data,
            context={"store": request.store},
        )
        serializer.is_valid(raise_exception=True)

        product_id = serializer.validated_data["product_id"]
        note = serializer.validated_data.get("note", "")

        from apps.products.models import Product

        wishlist = self.get_object()
        product = Product.objects.get(id=product_id, store=request.store)

        item, created = WishlistItem.objects.get_or_create(
            wishlist=wishlist,
            product=product,
            defaults={"note": note},
        )

        if not created and note:
            item.note = note
            item.save(update_fields=["note"])

        return Response(
            WishlistSerializer(wishlist).data,
            status=status.HTTP_200_OK if not created else status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["post"], url_path="remove")
    def remove_item(self, request):
        """Remove a product from the wishlist."""
        product_id = request.data.get("product_id")
        if not product_id:
            return Response(
                {"success": False, "error": {"code": "missing_field", "message": "product_id is required."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        wishlist = self.get_object()
        deleted, _ = WishlistItem.objects.filter(
            wishlist=wishlist,
            product_id=product_id,
        ).delete()

        if not deleted:
            return Response(
                {"success": False, "error": {"code": "not_found", "message": "Product not in wishlist."}},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(WishlistSerializer(wishlist).data)

    def destroy(self, request, *args, **kwargs):
        """Clear the entire wishlist."""
        wishlist = self.get_object()
        wishlist.items.all().delete()
        return Response(
            {"success": True, "message": "Wishlist cleared."},
            status=status.HTTP_200_OK,
        )


# =============================================================================
# Move to Cart (from wishlist)
# =============================================================================
class MoveToCartView(APIView):
    """
    Move a wishlist item to the cart.
    Removes the item from wishlist and adds it to cart.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, store_pk=None):
        product_id = request.data.get("product_id")
        if not product_id:
            return Response(
                {"success": False, "error": {"code": "missing_field", "message": "product_id is required."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        from apps.products.models import Product, ProductVariant

        from .models import Cart, CartItem, Wishlist, WishlistItem

        # Get the default variant for this product
        try:
            product = Product.objects.get(id=product_id, store__id=store_pk, is_active=True)
            variant = product.variants.filter(is_active=True).first()
            if not variant:
                # Use the product's base as a "default variant"
                variant = product.variants.first()
        except Product.DoesNotExist:
            return Response(
                {"success": False, "error": {"code": "not_found", "message": "Product not found."}},
                status=status.HTTP_404_NOT_FOUND,
            )

        if not variant:
            return Response(
                {"success": False, "error": {"code": "no_variant", "message": "No variant available for this product."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            # Add to cart
            cart, _ = Cart.objects.get_or_create(
                store_id=store_pk,
                user=request.user,
            )
            cart_item, created = CartItem.objects.get_or_create(
                cart=cart,
                variant=variant,
                defaults={
                    "quantity": 1,
                    "price_snapshot": variant.price,
                },
            )
            if not created:
                cart_item.quantity += 1
                cart_item.save(update_fields=["quantity", "updated_at"])

            # Remove from wishlist
            WishlistItem.objects.filter(
                wishlist__store_id=store_pk,
                wishlist__user=request.user,
                product_id=product_id,
            ).delete()

        return Response(
            {"success": True, "message": "Item moved to cart."},
            status=status.HTTP_200_OK,
        )
