"""
Admin configuration for the orders app.
"""
from django.contrib import admin

from .models import Coupon, CouponUsage, Order, OrderItem, Payment


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product_name", "variant_name", "sku", "price", "quantity", "line_total")


class PaymentInline(admin.TabularInline):
    model = Payment
    extra = 0
    readonly_fields = ("stripe_payment_id", "amount", "status", "created_at")


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "order_number", "store", "user", "status", "total",
        "item_count_admin", "paid_at", "created_at",
    )
    list_filter = ("status", "store")
    search_fields = ("order_number", "user__email")
    readonly_fields = (
        "order_number", "subtotal", "discount", "tax", "shipping_cost",
        "total", "paid_at", "shipped_at", "delivered_at", "cancelled_at",
        "created_at", "updated_at",
    )
    inlines = [OrderItemInline, PaymentInline]

    def item_count_admin(self, obj):
        return obj.items.count()
    item_count_admin.short_description = "Items"


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "order", "amount", "currency", "status", "method", "created_at")
    list_filter = ("status", "method")
    search_fields = ("stripe_payment_id",)


@admin.register(Coupon)
class CouponAdmin(admin.ModelAdmin):
    list_display = ("code", "store", "discount_type", "discount_value", "used_count", "max_uses", "is_active")
    list_filter = ("is_active", "discount_type", "store")
    search_fields = ("code",)


@admin.register(CouponUsage)
class CouponUsageAdmin(admin.ModelAdmin):
    list_display = ("coupon", "user", "order", "discount_amount", "used_at")
    search_fields = ("coupon__code", "user__email")
