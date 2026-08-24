"""
Serializers for the product catalog.
Uses different serializer classes for list vs detail to control payload size.
"""
from rest_framework import serializers

from .models import (
    Brand,
    Category,
    Inventory,
    Product,
    ProductImage,
    ProductVariant,
)


# =============================================================================
# Category
# =============================================================================
class CategoryListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for category listing."""

    product_count = serializers.IntegerField(read_only=True, default=0)
    children_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "parent",
            "image",
            "is_active",
            "sort_order",
            "product_count",
            "children_count",
        ]


class CategoryDetailSerializer(serializers.ModelSerializer):
    """Full serializer with nested children."""

    children = CategoryListSerializer(many=True, read_only=True)
    product_count = serializers.IntegerField(read_only=True, default=0)
    full_path = serializers.CharField(source="get_full_path", read_only=True)
    depth = serializers.IntegerField(read_only=True)

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "parent",
            "description",
            "image",
            "is_active",
            "sort_order",
            "children",
            "product_count",
            "full_path",
            "depth",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


class CategoryCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating/updating categories."""

    class Meta:
        model = Category
        fields = [
            "name",
            "slug",
            "parent",
            "description",
            "image",
            "is_active",
            "sort_order",
        ]
        read_only_fields = ["id"]

    def validate_parent(self, value):
        """Prevent setting self as parent."""
        if value and self.instance and value.pk == self.instance.pk:
            raise serializers.ValidationError("A category cannot be its own parent.")
        return value


# =============================================================================
# Brand
# =============================================================================
class BrandListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = [
            "id",
            "name",
            "slug",
            "logo",
            "is_active",
            "created_at",
        ]


class BrandDetailSerializer(serializers.ModelSerializer):
    product_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Brand
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "logo",
            "website",
            "is_active",
            "product_count",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


# =============================================================================
# Product Image
# =============================================================================
class ProductImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = [
            "id",
            "image",
            "alt_text",
            "sort_order",
            "is_primary",
            "created_at",
        ]
        read_only_fields = ["id", "created_at"]


# =============================================================================
# Inventory
# =============================================================================
class InventorySerializer(serializers.ModelSerializer):
    available_quantity = serializers.IntegerField(read_only=True)
    is_in_stock = serializers.BooleanField(read_only=True)
    is_low_stock = serializers.BooleanField(read_only=True)

    class Meta:
        model = Inventory
        fields = [
            "id",
            "variant",
            "quantity",
            "reserved",
            "available_quantity",
            "low_stock_threshold",
            "allow_backorder",
            "is_in_stock",
            "is_low_stock",
            "last_restocked_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "available_quantity",
            "is_in_stock",
            "is_low_stock",
            "last_restocked_at",
            "updated_at",
        ]


class InventoryUpdateSerializer(serializers.Serializer):
    """Serializer for stock adjustment actions."""

    quantity = serializers.IntegerField(min_value=1)

    def validate_quantity(self, value):
        if value <= 0:
            raise serializers.ValidationError("Quantity must be positive.")
        return value


# =============================================================================
# Product Variant
# =============================================================================
class ProductVariantListSerializer(serializers.ModelSerializer):
    in_stock = serializers.BooleanField(read_only=True)
    stock_quantity = serializers.IntegerField(read_only=True)

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "name",
            "sku",
            "price",
            "compare_at_price",
            "attributes",
            "is_active",
            "in_stock",
            "stock_quantity",
        ]


class ProductVariantDetailSerializer(serializers.ModelSerializer):
    inventory = InventorySerializer(read_only=True)
    in_stock = serializers.BooleanField(read_only=True)
    stock_quantity = serializers.IntegerField(read_only=True)

    class Meta:
        model = ProductVariant
        fields = [
            "id",
            "product",
            "name",
            "sku",
            "price",
            "compare_at_price",
            "weight",
            "attributes",
            "is_active",
            "inventory",
            "in_stock",
            "stock_quantity",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class ProductVariantCreateSerializer(serializers.ModelSerializer):
    """Create variant with optional inventory in one call."""

    inventory = InventorySerializer(required=False)

    class Meta:
        model = ProductVariant
        fields = [
            "name",
            "sku",
            "price",
            "compare_at_price",
            "weight",
            "attributes",
            "is_active",
            "inventory",
        ]

    def create(self, validated_data):
        inventory_data = validated_data.pop("inventory", None)
        variant = ProductVariant.objects.create(**validated_data)
        if inventory_data:
            Inventory.objects.create(variant=variant, **inventory_data)
        else:
            # Create default inventory with 0 stock
            Inventory.objects.create(variant=variant)
        return variant


# =============================================================================
# Product
# =============================================================================
class ProductListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for product listing / search results."""

    category_name = serializers.CharField(source="category.name", read_only=True, default="")
    brand_name = serializers.CharField(source="brand.name", read_only=True, default="")
    primary_image = serializers.URLField(read_only=True)
    min_price = serializers.FloatField(read_only=True)
    max_price = serializers.FloatField(read_only=True)
    total_stock = serializers.IntegerField(read_only=True)
    variant_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "category",
            "category_name",
            "brand",
            "brand_name",
            "product_type",
            "price",
            "compare_at_price",
            "is_active",
            "is_featured",
            "primary_image",
            "min_price",
            "max_price",
            "total_stock",
            "variant_count",
            "created_at",
        ]


class ProductDetailSerializer(serializers.ModelSerializer):
    """Full product detail with nested variants, images, and category info."""

    category_name = serializers.CharField(source="category.name", read_only=True, default="")
    brand_name = serializers.CharField(source="brand.name", read_only=True, default="")
    variants = ProductVariantListSerializer(many=True, read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    min_price = serializers.FloatField(read_only=True)
    max_price = serializers.FloatField(read_only=True)
    total_stock = serializers.IntegerField(read_only=True)
    primary_image = serializers.URLField(read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "category",
            "category_name",
            "brand",
            "brand_name",
            "product_type",
            "sku",
            "price",
            "compare_at_price",
            "cost_price",
            "weight",
            "length",
            "width",
            "height",
            "is_active",
            "is_featured",
            "is_digital",
            "tags",
            "meta_title",
            "meta_description",
            "variants",
            "images",
            "min_price",
            "max_price",
            "total_stock",
            "primary_image",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class ProductCreateSerializer(serializers.ModelSerializer):
    """Create product with optional variants and images."""

    variants = ProductVariantCreateSerializer(many=True, required=False)
    images = ProductImageSerializer(many=True, required=False)

    class Meta:
        model = Product
        fields = [
            "name",
            "slug",
            "description",
            "category",
            "brand",
            "product_type",
            "sku",
            "price",
            "compare_at_price",
            "cost_price",
            "weight",
            "length",
            "width",
            "height",
            "is_active",
            "is_featured",
            "is_digital",
            "tags",
            "meta_title",
            "meta_description",
            "variants",
            "images",
        ]
        read_only_fields = ["id"]

    def create(self, validated_data):
        variants_data = validated_data.pop("variants", [])
        images_data = validated_data.pop("images", [])

        product = Product.objects.create(**validated_data)

        for variant_data in variants_data:
            inventory_data = variant_data.pop("inventory", None)
            variant = ProductVariant.objects.create(product=product, **variant_data)
            if inventory_data:
                Inventory.objects.create(variant=variant, **inventory_data)
            else:
                Inventory.objects.create(variant=variant)

        for image_data in images_data:
            ProductImage.objects.create(product=product, **image_data)

        return product
