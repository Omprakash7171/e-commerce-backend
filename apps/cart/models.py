"""
Shopping Cart and Wishlist models.

Design decisions:
- Cart is scoped to a single store (you checkout from one store at a time).
- Anonymous users get a session-based cart (session_key field).
- Authenticated users get a user-based cart (user FK).
- CartItem stores price_snapshot — the price at time of add — so price changes
  don't retroactively affect items already in the cart.
- Wishlist is per-user per-store, with optional notes per item.
"""
import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.stores.base import TenantModel


# =============================================================================
# Cart
# =============================================================================
class Cart(TenantModel):
    """
    Shopping cart. One cart per user per store.
    Anonymous carts use session_key; authenticated carts use user FK.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="carts",
        help_text=_("Set for authenticated users. Null for anonymous."),
    )
    session_key = models.CharField(
        max_length=255,
        blank=True,
        default="",
        db_index=True,
        help_text=_("Session key for anonymous carts."),
    )
    coupon = models.ForeignKey(
        "orders.Coupon",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="carts",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("cart")
        verbose_name_plural = _("carts")
        indexes = [
            models.Index(fields=["store", "user"], name="idx_cart_store_user"),
            models.Index(fields=["session_key"], name="idx_cart_session"),
        ]
        unique_together = [
            # One cart per user per store
            ("store", "user"),
        ]

    def __str__(self) -> str:
        owner = self.user.email if self.user else f"session:{self.session_key}"
        return f"Cart({owner})"

    # -------------------------------------------------------------------------
    # Calculated properties
    # -------------------------------------------------------------------------
    @property
    def items(self) -> models.QuerySet:
        return self.cart_items.select_related("variant", "variant__product")

    @property
    def item_count(self) -> int:
        return self.cart_items.count()

    @property
    def subtotal(self) -> float:
        """Sum of (price_snapshot * quantity) for all items."""
        return sum(
            float(item.price_snapshot) * item.quantity
            for item in self.cart_items.all()
        )

    @property
    def discount(self) -> float:
        """Discount amount from applied coupon."""
        if self.coupon:
            return float(self.coupon.calculate_discount(self.subtotal))
        return 0.0

    @property
    def total(self) -> float:
        """Final total after discount."""
        return max(0.0, self.subtotal - self.discount)

    @property
    def currency(self) -> str:
        return self.store.currency if self.store else "USD"

    # -------------------------------------------------------------------------
    # Cart operations (atomic where needed)
    # -------------------------------------------------------------------------
    def clear(self) -> None:
        """Remove all items from the cart."""
        self.cart_items.all().delete()

    def get_item(self, variant_id: uuid.UUID) -> "CartItem | None":
        """Get a specific cart item by variant ID."""
        return self.cart_items.filter(variant_id=variant_id).first()


class CartItem(models.Model):
    """
    Individual item in a cart.
    Stores a price_snapshot to handle price changes after item was added.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    cart = models.ForeignKey(
        Cart,
        on_delete=models.CASCADE,
        related_name="cart_items",
    )
    variant = models.ForeignKey(
        "products.ProductVariant",
        on_delete=models.CASCADE,
        related_name="cart_items",
    )
    quantity = models.PositiveIntegerField(
        default=1,
        validators=[MinValueValidator(1)],
    )
    price_snapshot = models.DecimalField(
        _("price at time of add"),
        max_digits=10,
        decimal_places=2,
        help_text=_("Price when the item was added to the cart. Protected from price changes."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("cart item")
        verbose_name_plural = _("cart items")
        unique_together = [("cart", "variant")]
        indexes = [
            models.Index(fields=["cart", "variant"], name="idx_cartitem_cart_variant"),
        ]

    def __str__(self) -> str:
        return f"{self.variant.name} x{self.quantity}"

    @property
    def line_total(self) -> float:
        """price_snapshot * quantity."""
        return float(self.price_snapshot) * self.quantity

    @property
    def current_price(self) -> float:
        """Current price of the variant (for comparison with snapshot)."""
        return float(self.variant.price)

    @property
    def price_changed(self) -> bool:
        """Check if the price has changed since the item was added."""
        return float(self.price_snapshot) != float(self.variant.price)


# =============================================================================
# Wishlist
# =============================================================================
class Wishlist(TenantModel):
    """
    User's wishlist per store.
    Contains a list of saved products.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wishlists",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("wishlist")
        verbose_name_plural = _("wishlists")
        unique_together = [("store", "user")]
        indexes = [
            models.Index(fields=["store", "user"], name="idx_wishlist_store_user"),
        ]

    def __str__(self) -> str:
        return f"Wishlist({self.user.email}) - {self.store.name}"

    @property
    def item_count(self) -> int:
        return self.items.count()


class WishlistItem(models.Model):
    """A saved product in a wishlist, with optional note."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    wishlist = models.ForeignKey(
        Wishlist,
        on_delete=models.CASCADE,
        related_name="items",
    )
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="wishlist_items",
    )
    note = models.CharField(
        _("note"),
        max_length=500,
        blank=True,
        default="",
        help_text=_("User's personal note about this saved product."),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("wishlist item")
        verbose_name_plural = _("wishlist items")
        unique_together = [("wishlist", "product")]
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["wishlist", "product"], name="idx_wlitem_wishlist_product"),
        ]

    def __str__(self) -> str:
        return f"{self.product.name} in {self.wishlist}"
