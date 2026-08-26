"""
Order creation service.

Handles the checkout flow: cart → order with stock reservation,
coupon application, and payment initialization.
All in a single transaction for data integrity.
"""
import logging
import uuid
from datetime import datetime
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.cart.models import Cart
from apps.products.models import Inventory

from ..models import Coupon, CouponUsage, Order, OrderItem, Payment

logger = logging.getLogger("apps.orders")


def generate_order_number(store_name: str = "") -> str:
    """Generate a unique order number: ORD-YYYYMMDD-XXXX."""
    now = datetime.now()
    short_uuid = uuid.uuid4().hex[:6].upper()
    return f"ORD-{now.strftime('%Y%m%d')}-{short_uuid}"


class OrderService:
    """Service for creating and managing orders."""

    @staticmethod
    @transaction.atomic
    def create_order_from_cart(
        user,
        store,
        shipping_address: dict,
        billing_address: dict | None = None,
        coupon_code: str | None = None,
        customer_notes: str = "",
    ) -> Order:
        """
        Convert the user's cart into an order.

        Steps:
        1. Validate cart has items
        2. Validate stock availability for all items
        3. Calculate totals (subtotal, discount, tax, shipping)
        4. Create Order + OrderItems (snapshot prices)
        5. Reserve stock for all variants
        6. Apply coupon if provided
        7. Create initial Payment record
        8. Clear the cart

        Raises:
            CartEmptyError: if cart is empty
            InsufficientStockError: if any item is out of stock
            CouponError: if coupon is invalid
        """
        # 1. Get the user's cart
        try:
            cart = Cart.objects.get(store=store, user=user)
        except Cart.DoesNotExist as err:
            raise CartEmptyError("No cart found.") from err

        cart_items = list(
            cart.cart_items.select_related("variant", "variant__product", "variant__inventory").all()
        )

        if not cart_items:
            raise CartEmptyError("Your cart is empty.")

        # 2. Validate stock for all items
        for item in cart_items:
            inventory = getattr(item.variant, "inventory", None)
            if inventory and not inventory.allow_backorder:
                if inventory.available_quantity < item.quantity:
                    raise InsufficientStockError(
                        f"Insufficient stock for {item.variant.product.name} - {item.variant.name}. "
                        f"Available: {inventory.available_quantity}, requested: {item.quantity}."
                    )

        # 3. Calculate subtotal
        subtotal = sum(
            float(item.price_snapshot) * item.quantity
            for item in cart_items
        )

        # 4. Apply coupon
        discount = Decimal("0")
        coupon_obj = None
        if coupon_code:
            try:
                coupon_obj = Coupon.objects.get(
                    store=store,
                    code__iexact=coupon_code,
                )
            except Coupon.DoesNotExist as err:
                raise CouponError("Invalid coupon code.") from err

            is_valid, reason = coupon_obj.can_use(user, subtotal)
            if not is_valid:
                raise CouponError(reason)

            discount = Decimal(str(coupon_obj.calculate_discount(subtotal)))

        # 5. Calculate tax and shipping
        # Tax: simple percentage (in production, use a tax service)
        tax_rate = Decimal("0.08")  # 8% tax
        taxable_amount = subtotal - discount
        tax = (taxable_amount * tax_rate).quantize(Decimal("0.01"))

        # Shipping: free over $50, otherwise $5.99
        shipping_cost = Decimal("0") if subtotal >= 50 else Decimal("5.99")

        # Free shipping coupon override
        if coupon_obj and coupon_obj.discount_type == Coupon.DiscountType.FREE_SHIPPING:
            shipping_cost = Decimal("0")

        total = max(Decimal("0"), taxable_amount + tax + shipping_cost)

        # 6. Create Order
        order = Order.objects.create(
            store=store,
            user=user,
            order_number=generate_order_number(),
            subtotal=subtotal,
            discount=discount,
            tax=tax,
            shipping_cost=shipping_cost,
            total=total,
            currency=store.currency,
            shipping_address=shipping_address,
            billing_address=billing_address or shipping_address,
            customer_notes=customer_notes,
            coupon=coupon_obj,
        )

        # 7. Create OrderItems (price snapshot)
        for item in cart_items:
            OrderItem.objects.create(
                order=order,
                variant=item.variant,
                product_name=item.variant.product.name,
                variant_name=item.variant.name,
                sku=item.variant.sku,
                price=item.price_snapshot,
                quantity=item.quantity,
                line_total=Decimal(str(item.line_total)),
            )

        # 8. Reserve stock
        for item in cart_items:
            inventory = getattr(item.variant, "inventory", None)
            if inventory:
                inventory.reserve(item.quantity)

        # 9. Record coupon usage
        if coupon_obj:
            CouponUsage.objects.create(
                coupon=coupon_obj,
                user=user,
                order=order,
                discount_amount=discount,
            )
            coupon_obj.used_count += 1
            coupon_obj.save(update_fields=["used_count"])

        # 10. Create Payment record (pending)
        Payment.objects.create(
            store=store,
            order=order,
            amount=total,
            currency=store.currency,
        )

        # 11. Clear the cart
        cart.clear()

        logger.info(
            "Order created: %s by %s ($%s)",
            order.order_number,
            user.email,
            total,
        )

        return order

    @staticmethod
    @transaction.atomic
    def cancel_order(order: Order, reason: str = "") -> None:
        """
        Cancel an order and release reserved stock.
        Only allowed for pending/confirmed orders.
        """
        if not order.can_cancel:
            raise OrderCancellationError(
                f"Order in '{order.status}' status cannot be cancelled."
            )

        # Release reserved stock
        for item in order.items.select_related("variant__inventory").all():
            inventory = getattr(item.variant, "inventory", None)
            if inventory:
                inventory.release(item.quantity)

        # Release coupon usage
        if order.coupon:
            usage = CouponUsage.objects.filter(
                coupon=order.coupon,
                user=order.user,
                order=order,
            ).first()
            if usage:
                usage.delete()
            order.coupon.used_count = max(0, order.coupon.used_count - 1)
            order.coupon.save(update_fields=["used_count"])

        order.status = Order.Status.CANCELLED
        order.cancelled_at = timezone.now()
        order.save(update_fields=["status", "cancelled_at", "updated_at"])

        logger.info("Order cancelled: %s (reason: %s)", order.order_number, reason)

    @staticmethod
    @transaction.atomic
    def confirm_order(order: Order) -> None:
        """Confirm order after successful payment. Deducts stock."""
        if order.status != Order.Status.PENDING:
            raise OrderStatusError("Only pending orders can be confirmed.")

        # Deduct stock (was reserved at order creation)
        for item in order.items.select_related("variant__inventory").all():
            inventory = getattr(item.variant, "inventory", None)
            if inventory:
                inventory.deduct(item.quantity)

        order.status = Order.Status.CONFIRMED
        order.paid_at = timezone.now()
        order.save(update_fields=["status", "paid_at", "updated_at"])

        logger.info("Order confirmed: %s", order.order_number)


class CartEmptyError(Exception):
    pass


class InsufficientStockError(Exception):
    pass


class CouponError(Exception):
    pass


class OrderCancellationError(Exception):
    pass


class OrderStatusError(Exception):
    pass
