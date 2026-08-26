"""
Serializers for Cart and Wishlist.
Cart serializers handle price snapshots, stock validation, and total calculation.
"""
from rest_framework import serializers

from apps.products.serializers import ProductListSerializer, ProductVariantListSerializer

from .models import Cart, CartItem, Wishlist, WishlistItem


# =============================================================================
# Cart Item
# =============================================================================
class CartItemSerializer(serializers.ModelSerializer):
    """Serializer for reading cart items with calculated fields."""

    variant_name = serializers.CharField(source="variant.name", read_only=True)
    product_name = serializers.CharField(source="variant.product.name", read_only=True)
    product_slug = serializers.CharField(source="variant.product.slug", read_only=True)
    product_image = serializers.SerializerMethodField()
    line_total = serializers.FloatField(read_only=True)
    current_price = serializers.FloatField(read_only=True)
    price_changed = serializers.BooleanField(read_only=True)
    in_stock = serializers.BooleanField(source="variant.in_stock", read_only=True)
    attributes = serializers.JSONField(source="variant.attributes", read_only=True)

    class Meta:
        model = CartItem
        fields = [
            "id",
            "variant",
            "variant_name",
            "product_name",
            "product_slug",
            "product_image",
            "quantity",
            "price_snapshot",
            "current_price",
            "price_changed",
            "line_total",
            "in_stock",
            "attributes",
            "created_at",
        ]
        read_only_fields = ["id", "price_snapshot", "created_at"]

    def get_product_image(self, obj) -> str | None:
        return obj.variant.product.primary_image


class AddToCartSerializer(serializers.Serializer):
    """Serializer for adding items to the cart."""

    variant_id = serializers.UUIDField()
    quantity = serializers.IntegerField(min_value=1, default=1)

    def validate_variant_id(self, value):
        from apps.products.models import ProductVariant

        try:
            variant = ProductVariant.objects.select_related("product").get(
                id=value,
                is_active=True,
                product__is_active=True,
                product__store=self.context["store"],
            )
        except ProductVariant.DoesNotExist as err:
            raise serializers.ValidationError("Variant not found or inactive.") from err
        self.variant = variant
        return value

    def validate_quantity(self, value):
        if not hasattr(self, "variant"):
            return value
        # Check stock availability
        inventory = getattr(self.variant, "inventory", None)
        if inventory and not inventory.allow_backorder:
            if inventory.available_quantity < value:
                raise serializers.ValidationError(
                    f"Only {inventory.available_quantity} items available in stock."
                )
        return value

    def validate(self, attrs):
        attrs["variant"] = self.variant
        return attrs


class UpdateCartItemSerializer(serializers.Serializer):
    """Serializer for updating cart item quantity."""

    quantity = serializers.IntegerField(min_value=1)

    def validate_quantity(self, value):
        cart_item = self.context.get("cart_item")
        if cart_item:
            inventory = getattr(cart_item.variant, "inventory", None)
            if inventory and not inventory.allow_backorder:
                if inventory.available_quantity < value:
                    raise serializers.ValidationError(
                        f"Only {inventory.available_quantity} items available in stock."
                    )
        return value


# =============================================================================
# Cart
# =============================================================================
class CartSerializer(serializers.ModelSerializer):
    """Full cart representation with items and calculated totals."""

    items = CartItemSerializer(many=True, read_only=True)
    item_count = serializers.IntegerField(read_only=True)
    subtotal = serializers.FloatField(read_only=True)
    discount = serializers.FloatField(read_only=True)
    total = serializers.FloatField(read_only=True)
    currency = serializers.CharField(read_only=True)

    class Meta:
        model = Cart
        fields = [
            "id",
            "store",
            "items",
            "item_count",
            "subtotal",
            "discount",
            "total",
            "currency",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class CartSummarySerializer(serializers.ModelSerializer):
    """Lightweight cart summary (for header badge, etc.)."""

    item_count = serializers.IntegerField(read_only=True)
    total = serializers.FloatField(read_only=True)

    class Meta:
        model = Cart
        fields = ["id", "item_count", "total", "updated_at"]


# =============================================================================
# Wishlist Item
# =============================================================================
class WishlistItemSerializer(serializers.ModelSerializer):
    """Serializer for reading wishlist items with product details."""

    product = ProductListSerializer(read_only=True)
    product_id = serializers.UUIDField(write_only=True)

    class Meta:
        model = WishlistItem
        fields = [
            "id",
            "product",
            "product_id",
            "note",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]

    def validate_product_id(self, value):
        from apps.products.models import Product

        store = self.context["store"]
        try:
            Product.objects.get(id=value, store=store, is_active=True)
        except Product.DoesNotExist as err:
            raise serializers.ValidationError("Product not found in this store.") from err
        return value


class AddWishlistItemSerializer(serializers.Serializer):
    """Serializer for adding a product to the wishlist."""

    product_id = serializers.UUIDField()
    note = serializers.CharField(max_length=500, required=False, default="")

    def validate_product_id(self, value):
        from apps.products.models import Product

        store = self.context["store"]
        try:
            Product.objects.get(id=value, store=store, is_active=True)
        except Product.DoesNotExist as err:
            raise serializers.ValidationError("Product not found in this store.") from err
        return value


# =============================================================================
# Wishlist
# =============================================================================
class WishlistSerializer(serializers.ModelSerializer):
    """Full wishlist with nested items."""

    items = WishlistItemSerializer(many=True, read_only=True)
    item_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Wishlist
        fields = [
            "id",
            "store",
            "items",
            "item_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class WishlistSummarySerializer(serializers.ModelSerializer):
    """Lightweight wishlist summary."""

    item_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Wishlist
        fields = ["id", "item_count", "updated_at"]
