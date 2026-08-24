"""
Order, OrderItem, Payment, Coupon, and CouponUsage models.

The checkout flow:
1. User reviews cart → clicks "Checkout"
2. System creates Order + OrderItems from cart (with price snapshot)
3. Stock is reserved via Inventory.reserve()
4. Stripe PaymentIntent is created
5. Frontend confirms payment via Stripe.js
6. Webhook confirms → Order status = CONFIRMED, stock deducted
7. Shipping updates → Order status progresses through fulfillment

Design decisions:
- Order items snapshot product data (name, price, SKU) so historical
  orders are accurate even if the product changes later.
- Payments are separate from orders to support partial payments, refunds,
  and multiple payment attempts.
- CouponUsage tracks who used which coupon and when (for abuse prevention).
"""
import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.stores.base import TenantModel


# =============================================================================
# Order
# =============================================================================
class Order(TenantModel):
    """
    Customer order. Created from cart at checkout.
    Contains all financial totals and shipping/billing addresses.
    """

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending Payment")
        CONFIRMED = "confirmed", _("Payment Confirmed")
        PROCESSING = "processing", _("Processing")
        SHIPPED = "shipped", _("Shipped")
        DELIVERED = "delivered", _("Delivered")
        CANCELLED = "cancelled", _("Cancelled")
        REFUNDED = "refunded", _("Refunded")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order_number = models.CharField(
        _("order number"),
        max_length=32,
        unique=True,
        db_index=True,
        help_text=_("Human-readable order number, e.g., ORD-20240101-ABC123"),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="orders",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
        db_index=True,
    )
    # Financial
    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    discount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    tax = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    shipping_cost = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, default="USD")
    # Addresses (JSON for flexibility)
    shipping_address = models.JSONField(default=dict, blank=True)
    billing_address = models.JSONField(default=dict, blank=True)
    # Notes
    customer_notes = models.TextField(blank=True, default="")
    internal_notes = models.TextField(
        blank=True,
        default="",
        help_text=_("Internal notes (not visible to customer)."),
    )
    # Coupon
    coupon = models.ForeignKey(
        "Coupon",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="orders",
    )
    # Timestamps
    paid_at = models.DateTimeField(null=True, blank=True)
    shipped_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("order")
        verbose_name_plural = _("orders")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["store", "user"], name="idx_order_store_user"),
            models.Index(fields=["store", "status"], name="idx_order_store_status"),
            models.Index(fields=["order_number"], name="idx_order_number"),
            models.Index(fields=["created_at"], name="idx_order_created"),
        ]

    def __str__(self) -> str:
        return f"Order {self.order_number}"

    @property
    def item_count(self) -> int:
        return self.items.count()

    @property
    def can_cancel(self) -> bool:
        return self.status in (self.Status.PENDING, self.Status.CONFIRMED)

    @property
    def can_refund(self) -> bool:
        return self.status in (
            self.Status.CONFIRMED,
            self.Status.PROCESSING,
            self.Status.SHIPPED,
        )


# =============================================================================
# OrderItem
# =============================================================================
class OrderItem(models.Model):
    """
    Snapshot of a product variant at the time of purchase.
    Stores the price, name, SKU, etc. so historical orders remain accurate.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.SET_NULL,
        null=True,
        related_name="order_items",
    )
    # Snapshot fields (copied from variant/product at time of purchase)
    product_name = models.CharField(max_length=255)
    variant_name = models.CharField(max_length=255, blank=True, default="")
    sku = models.CharField(max_length=100, blank=True, default="")
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.PositiveIntegerField(default=1)
    line_total = models.DecimalField(max_digits=10, decimal_places=2)

    class Meta:
        verbose_name = _("order item")
        verbose_name_plural = _("order items")

    def __str__(self) -> str:
        return f"{self.product_name} x{self.quantity}"


# =============================================================================
# Payment
# =============================================================================
class Payment(TenantModel):
    """
    Payment record linked to an order.
    Supports multiple payments per order (partial payments, retries).
    """

    class Status(models.TextChoices):
        PENDING = "pending", _("Pending")
        SUCCEEDED = "succeeded", _("Succeeded")
        FAILED = "failed", _("Failed")
        REFUNDED = "refunded", _("Refunded")
        PARTIALLY_REFUNDED = "partially_refunded", _("Partially Refunded")

    class Method(models.TextChoices):
        STRIPE = "stripe", _("Stripe")
        MANUAL = "manual", _("Manual")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    order = models.ForeignKey(
        Order,
        on_delete=models.CASCADE,
        related_name="payments",
    )
    stripe_payment_id = models.CharField(
        _("Stripe PaymentIntent ID"),
        max_length=255,
        blank=True,
        default="",
        db_index=True,
    )
    stripe_client_secret = models.CharField(
        max_length=255,
        blank=True,
        default="",
    )
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=3, default="USD")
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    method = models.CharField(
        max_length=20,
        choices=Method.choices,
        default=Method.STRIPE,
    )
    refund_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        help_text=_("Total amount refunded."),
    )
    metadata = models.JSONField(
        default=dict,
        blank=True,
        help_text=_("Additional payment data from Stripe."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("payment")
        verbose_name_plural = _("payments")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["order"], name="idx_payment_order"),
            models.Index(fields=["stripe_payment_id"], name="idx_payment_stripe"),
        ]

    def __str__(self) -> str:
        return f"Payment {self.id} - ${self.amount} ({self.status})"

    @property
    def is_refundable(self) -> bool:
        return self.status == self.Status.SUCCEEDED and self.refund_amount < self.amount

    @property
    def refundable_amount(self) -> float:
        return float(self.amount) - float(self.refund_amount)


# =============================================================================
# Coupon
# =============================================================================
class Coupon(TenantModel):
    """
    Discount coupon for a store.

    Types:
    - percentage: 10% off (discount_value = 10)
    - fixed: $5 off (discount_value = 5)
    - free_shipping: Free shipping (discount_value = 0)
    """

    class DiscountType(models.TextChoices):
        PERCENTAGE = "percentage", _("Percentage Off")
        FIXED = "fixed", _("Fixed Amount Off")
        FREE_SHIPPING = "free_shipping", _("Free Shipping")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(
        _("coupon code"),
        max_length=50,
        help_text=_("Customer-facing code, e.g., SUMMER10"),
    )
    description = models.TextField(blank=True, default="")
    discount_type = models.CharField(
        max_length=20,
        choices=DiscountType.choices,
    )
    discount_value = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        help_text=_("Percentage (0-100) or fixed amount."),
    )
    min_order_amount = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0,
        help_text=_("Minimum cart subtotal to apply this coupon."),
    )
    max_uses = models.PositiveIntegerField(
        default=0,
        help_text=_("Maximum total uses. 0 = unlimited."),
    )
    max_uses_per_user = models.PositiveIntegerField(
        default=1,
        help_text=_("Maximum uses per user. 0 = unlimited."),
    )
    used_count = models.PositiveIntegerField(default=0)
    valid_from = models.DateTimeField()
    valid_until = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    # Optional: limit to specific products/categories
    applicable_products = models.ManyToManyField(
        "products.Product",
        blank=True,
        related_name="coupons",
    )
    applicable_categories = models.ManyToManyField(
        "products.Category",
        blank=True,
        related_name="coupons",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("coupon")
        verbose_name_plural = _("coupons")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["store", "code"], name="idx_coupon_store_code"),
            models.Index(fields=["is_active", "valid_from", "valid_until"], name="idx_coupon_validity"),
        ]
        unique_together = [("store", "code")]

    def __str__(self) -> str:
        return f"{self.code} ({self.get_discount_type_display()})"

    @property
    def is_valid(self) -> bool:
        now = timezone.now()
        return (
            self.is_active
            and self.valid_from <= now <= self.valid_until
            and (self.max_uses == 0 or self.used_count < self.max_uses)
        )

    def calculate_discount(self, subtotal: float) -> float:
        """Calculate the discount amount for a given subtotal."""
        if not self.is_valid:
            return 0.0

        if subtotal < float(self.min_order_amount):
            return 0.0

        if self.discount_type == self.DiscountType.PERCENTAGE:
            return round(subtotal * float(self.discount_value) / 100, 2)
        elif self.discount_type == self.DiscountType.FIXED:
            return min(float(self.discount_value), subtotal)
        elif self.discount_type == self.DiscountType.FREE_SHIPPING:
            return 0.0  # Handled separately in order calculation

        return 0.0

    def can_use(self, user, subtotal: float) -> tuple[bool, str]:
        """Check if a user can use this coupon. Returns (is_valid, reason)."""
        if not self.is_valid:
            return False, "Coupon is expired or inactive."

        if subtotal < float(self.min_order_amount):
            return False, f"Minimum order amount is ${self.min_order_amount}."

        if self.max_uses > 0 and self.used_count >= self.max_uses:
            return False, "Coupon has reached maximum uses."

        if self.max_uses_per_user > 0:
            user_uses = CouponUsage.objects.filter(
                coupon=self,
                user=user,
            ).count()
            if user_uses >= self.max_uses_per_user:
                return False, "You have already used this coupon."

        return True, "Valid"


# =============================================================================
# Coupon Usage
# =============================================================================
class CouponUsage(models.Model):
    """Track coupon usage per user per order."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    coupon = models.ForeignKey(Coupon, on_delete=models.CASCADE, related_name="usages")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="coupon_usages",
    )
    order = models.ForeignKey(
        Order,
        on_delete=models.SET_NULL,
        null=True,
        related_name="coupon_usages",
    )
    discount_amount = models.DecimalField(max_digits=10, decimal_places=2)
    used_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("coupon usage")
        verbose_name_plural = _("coupon usages")
        indexes = [
            models.Index(fields=["coupon", "user"], name="idx_usage_coupon_user"),
        ]

    def __str__(self) -> str:
        return f"{self.user.email} used {self.coupon.code}"
