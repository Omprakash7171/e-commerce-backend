"""
Serializers for Orders, Payments, and Coupons.
"""
from django.contrib.auth import get_user_model
from rest_framework import serializers

from .models import Coupon, CouponUsage, Order, OrderItem, Payment

User = get_user_model()


# =============================================================================
# Order Item
# =============================================================================
class OrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            "id",
            "product_name",
            "variant_name",
            "sku",
            "price",
            "quantity",
            "line_total",
        ]


# =============================================================================
# Payment
# =============================================================================
class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "stripe_payment_id",
            "amount",
            "currency",
            "status",
            "method",
            "refund_amount",
            "created_at",
        ]
        read_only_fields = fields


# =============================================================================
# Order
# =============================================================================
class OrderListSerializer(serializers.ModelSerializer):
    """Lightweight serializer for order listing."""

    item_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Order
        fields = [
            "id",
            "order_number",
            "status",
            "subtotal",
            "discount",
            "tax",
            "shipping_cost",
            "total",
            "currency",
            "item_count",
            "created_at",
            "updated_at",
        ]


class OrderDetailSerializer(serializers.ModelSerializer):
    """Full order detail with items and payments."""

    items = OrderItemSerializer(many=True, read_only=True)
    payments = PaymentSerializer(many=True, read_only=True)
    user_email = serializers.EmailField(source="user.email", read_only=True)
    coupon_code = serializers.CharField(source="coupon.code", read_only=True, default=None)
    can_cancel = serializers.BooleanField(read_only=True)
    can_refund = serializers.BooleanField(read_only=True)

    class Meta:
        model = Order
        fields = [
            "id",
            "order_number",
            "user",
            "user_email",
            "status",
            "subtotal",
            "discount",
            "tax",
            "shipping_cost",
            "total",
            "currency",
            "shipping_address",
            "billing_address",
            "customer_notes",
            "internal_notes",
            "coupon",
            "coupon_code",
            "items",
            "payments",
            "can_cancel",
            "can_refund",
            "paid_at",
            "shipped_at",
            "delivered_at",
            "cancelled_at",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "order_number",
            "user",
            "subtotal",
            "discount",
            "tax",
            "shipping_cost",
            "total",
            "currency",
            "coupon",
            "paid_at",
            "shipped_at",
            "delivered_at",
            "cancelled_at",
            "created_at",
            "updated_at",
        ]


class CheckoutSerializer(serializers.Serializer):
    """Serializer for the checkout request."""

    shipping_address = serializers.DictField()
    billing_address = serializers.DictField(required=False)
    coupon_code = serializers.CharField(required=False, allow_blank=True)
    customer_notes = serializers.CharField(required=False, allow_blank=True)

    def validate_shipping_address(self, value):
        required_fields = ["line1", "city", "state", "postal_code", "country"]
        missing = [f for f in required_fields if f not in value]
        if missing:
            raise serializers.ValidationError(
                f"Missing required address fields: {', '.join(missing)}"
            )
        return value


class OrderStatusUpdateSerializer(serializers.Serializer):
    """For store staff to update order status."""

    status = serializers.ChoiceField(choices=Order.Status.choices)
    tracking_number = serializers.CharField(required=False, allow_blank=True)
    internal_notes = serializers.CharField(required=False, allow_blank=True)


class CancelOrderSerializer(serializers.Serializer):
    """For cancelling an order."""

    reason = serializers.CharField(required=False, allow_blank=True)


# =============================================================================
# Coupon
# =============================================================================
class CouponListSerializer(serializers.ModelSerializer):
    is_valid = serializers.BooleanField(read_only=True)

    class Meta:
        model = Coupon
        fields = [
            "id",
            "code",
            "description",
            "discount_type",
            "discount_value",
            "min_order_amount",
            "max_uses",
            "used_count",
            "valid_from",
            "valid_until",
            "is_active",
            "is_valid",
            "created_at",
        ]


class CouponDetailSerializer(serializers.ModelSerializer):
    is_valid = serializers.BooleanField(read_only=True)

    class Meta:
        model = Coupon
        fields = [
            "id",
            "code",
            "description",
            "discount_type",
            "discount_value",
            "min_order_amount",
            "max_uses",
            "max_uses_per_user",
            "used_count",
            "valid_from",
            "valid_until",
            "is_active",
            "is_valid",
            "created_at",
        ]
        read_only_fields = ["id", "used_count", "created_at"]


class CouponCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Coupon
        fields = [
            "code",
            "description",
            "discount_type",
            "discount_value",
            "min_order_amount",
            "max_uses",
            "max_uses_per_user",
            "valid_from",
            "valid_until",
            "is_active",
        ]

    def validate(self, attrs):
        if attrs.get("discount_type") == Coupon.DiscountType.PERCCENTAGE:
            if attrs.get("discount_value", 0) > 100:
                raise serializers.ValidationError(
                    {"discount_value": "Percentage discount cannot exceed 100%."}
                )
        if attrs.get("valid_from") and attrs.get("valid_until"):
            if attrs["valid_from"] >= attrs["valid_until"]:
                raise serializers.ValidationError(
                    {"valid_until": "End date must be after start date."}
                )
        return attrs


class ValidateCouponSerializer(serializers.Serializer):
    """For validating a coupon code against the cart."""

    coupon_code = serializers.CharField()
    subtotal = serializers.DecimalField(max_digits=10, decimal_places=2)
