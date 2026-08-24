"""
Admin configuration for the cart and wishlist app.
"""
from django.contrib import admin

from .models import Cart, CartItem, Wishlist, WishlistItem


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    readonly_fields = ("price_snapshot", "line_total_display")

    def line_total_display(self, obj):
        if obj.pk:
            return f"${obj.line_total:.2f}"
        return "-"
    line_total_display.short_description = "Line Total"


class WishlistItemInline(admin.TabularInline):
    model = WishlistItem
    extra = 0


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ("id", "store", "user", "session_key", "item_count_admin", "total_admin", "updated_at")
    list_filter = ("store",)
    search_fields = ("user__email", "session_key")
    inlines = [CartItemInline]
    readonly_fields = ("created_at", "updated_at")

    def item_count_admin(self, obj):
        return obj.cart_items.count()
    item_count_admin.short_description = "Items"

    def total_admin(self, obj):
        return f"${obj.total:.2f}"
    total_admin.short_description = "Total"


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):
    list_display = ("id", "store", "user", "item_count_admin", "updated_at")
    list_filter = ("store",)
    search_fields = ("user__email",)
    inlines = [WishlistItemInline]
    readonly_fields = ("created_at", "updated_at")

    def item_count_admin(self, obj):
        return obj.items.count()
    item_count_admin.short_description = "Items"
