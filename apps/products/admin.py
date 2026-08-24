"""
Admin configuration for the products app.
"""
from django.contrib import admin
from django.utils.html import format_html

from .models import Brand, Category, Inventory, Product, ProductImage, ProductVariant


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    fields = ("name", "sku", "price", "is_active")


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 0
    fields = ("image", "alt_text", "sort_order", "is_primary")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "store", "parent", "is_active", "sort_order", "product_count_admin")
    list_filter = ("is_active", "store")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    raw_id_fields = ("parent",)

    def product_count_admin(self, obj):
        return obj.products.filter(is_active=True).count()
    product_count_admin.short_description = "Products"


@admin.register(Brand)
class BrandAdmin(admin.ModelAdmin):
    list_display = ("name", "store", "is_active", "created_at")
    list_filter = ("is_active", "store")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name", "store", "category", "brand", "price",
        "sku", "is_active", "is_featured", "created_at",
    )
    list_filter = ("is_active", "is_featured", "product_type", "store")
    search_fields = ("name", "sku", "description")
    prepopulated_fields = {"slug": ("name",)}
    raw_id_fields = ("category", "brand")
    inlines = [ProductVariantInline, ProductImageInline]
    readonly_fields = ("created_at", "updated_at")


@admin.register(ProductVariant)
class ProductVariantAdmin(admin.ModelAdmin):
    list_display = ("name", "product", "sku", "price", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "sku")


@admin.register(ProductImage)
class ProductImageAdmin(admin.ModelAdmin):
    list_display = ("product", "alt_text", "sort_order", "is_primary")
    list_filter = ("is_primary",)


@admin.register(Inventory)
class InventoryAdmin(admin.ModelAdmin):
    list_display = ("variant", "quantity", "reserved", "available_quantity_admin", "low_stock_threshold", "is_low_stock")
    list_filter = ("allow_backorder",)

    def available_quantity_admin(self, obj):
        return obj.available_quantity
    available_quantity_admin.short_description = "Available"

    def is_low_stock(self, obj):
        return obj.is_low_stock
    is_low_stock.boolean = True
