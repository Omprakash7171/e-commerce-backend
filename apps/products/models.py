"""
Product catalog models: Category, Brand, Product, Variant, Image, Inventory.

All models (except Image) inherit from TenantModel for automatic tenant scoping.
Design choices:
- Category uses MPTT-like self-referential FK (avoids extra dependency)
- Product has a base price; variants can override it
- SKU is unique per store, not globally (two stores can have same SKU)
- Inventory is per-variant, not per-product (a T-shirt has variants by size+color)
"""
import uuid

from django.core.validators import MinValueValidator
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _

from apps.stores.base import TenantModel


# =============================================================================
# Category (Tree Structure)
# =============================================================================
class Category(TenantModel):
    """
    Hierarchical product category.
    Uses parent self-FK for tree structure (avoids django-mptt dependency).

    Example:
        Electronics > Phones > Smartphones
        Electronics > Laptops > Gaming Laptops
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_("category name"), max_length=255)
    slug = models.SlugField(
        max_length=255,
        db_index=True,
        help_text=_("Auto-generated from name."),
    )
    parent = models.ForeignKey(
        "self",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="children",
        help_text=_("Parent category. Leave blank for top-level."),
    )
    description = models.TextField(blank=True, default="")
    image = models.ImageField(
        upload_to="categories/%Y/%m/",
        blank=True,
        null=True,
    )
    is_active = models.BooleanField(default=True)
    sort_order = models.IntegerField(
        default=0,
        help_text=_("Lower numbers appear first."),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("category")
        verbose_name_plural = _("categories")
        ordering = ["sort_order", "name"]
        indexes = [
            models.Index(fields=["store", "parent"], name="idx_cat_store_parent"),
            models.Index(fields=["store", "slug"], name="idx_cat_store_slug"),
            models.Index(fields=["sort_order"], name="idx_cat_sort"),
        ]

    def __str__(self) -> str:
        return self.get_full_path()

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(self.name)
            base_slug = self.slug
            counter = 1
            while Category.objects.filter(
                store=self.store, slug=self.slug
            ).exclude(pk=self.pk).exists():
                self.slug = f"{base_slug}-{counter}"
                counter += 1
        super().save(*args, **kwargs)

    def get_full_path(self) -> str:
        """Return the full category path: Electronics > Phones > Smartphones."""
        parts = [self.name]
        parent = self.parent
        while parent:
            parts.insert(0, parent.name)
            parent = parent.parent
        return " > ".join(parts)

    @property
    def depth(self) -> int:
        """Return the depth level (0 = root)."""
        depth = 0
        parent = self.parent
        while parent:
            depth += 1
            parent = parent.parent
        return depth

    @property
    def product_count(self) -> int:
        return self.products.filter(is_active=True).count()


# =============================================================================
# Brand
# =============================================================================
class Brand(TenantModel):
    """Product brand (e.g., Nike, Apple, Samsung)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_("brand name"), max_length=255)
    slug = models.SlugField(max_length=255, db_index=True)
    description = models.TextField(blank=True, default="")
    logo = models.ImageField(
        upload_to="brands/logos/%Y/%m/",
        blank=True,
        null=True,
    )
    website = models.URLField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("brand")
        verbose_name_plural = _("brands")
        ordering = ["name"]
        indexes = [
            models.Index(fields=["store", "slug"], name="idx_brand_store_slug"),
            models.Index(fields=["store", "is_active"], name="idx_brand_store_active"),
        ]
        unique_together = [("store", "slug")]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)


# =============================================================================
# Product
# =============================================================================
class Product(TenantModel):
    """
    Core product model.
    Holds base info; price & stock are managed at the Variant level.

    Why separate Product and Variant?
    - A "T-Shirt" is the product
    - "T-Shirt - Red - Large" is a variant with its own SKU, price, stock
    - Products without variants use a "default variant" pattern
    """

    class ProductType(models.TextChoices):
        PHYSICAL = "physical", _("Physical")
        DIGITAL = "digital", _("Digital")
        SERVICE = "service", _("Service")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(_("product name"), max_length=255)
    slug = models.SlugField(max_length=255, db_index=True)
    description = models.TextField(blank=True, default="")
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
    )
    brand = models.ForeignKey(
        Brand,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="products",
    )
    product_type = models.CharField(
        max_length=20,
        choices=ProductType.choices,
        default=ProductType.PHYSICAL,
    )
    sku = models.CharField(
        _("base SKU"),
        max_length=100,
        blank=True,
        default="",
        help_text=_("Stock Keeping Unit. Unique per store."),
    )
    price = models.DecimalField(
        _("base price"),
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        help_text=_("Base price. Variants can override this."),
    )
    compare_at_price = models.DecimalField(
        _("compare at price"),
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_("Original price before discount (for showing sale)."),
    )
    cost_price = models.DecimalField(
        _("cost price"),
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_("Your cost. Used for profit margin calculations."),
    )
    weight = models.DecimalField(
        max_digits=8,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_("Weight in kg."),
    )
    length = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    width = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    height = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    is_featured = models.BooleanField(default=False)
    is_digital = models.BooleanField(
        default=False,
        help_text=_("Digital products don't require shipping."),
    )
    tags = models.JSONField(
        default=list,
        blank=True,
        help_text=_('Tags for search: ["summer", "sale", "new"]'),
    )
    meta_title = models.CharField(max_length=255, blank=True, default="")
    meta_description = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("product")
        verbose_name_plural = _("products")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["store", "slug"], name="idx_product_store_slug"),
            models.Index(fields=["store", "category"], name="idx_product_store_cat"),
            models.Index(fields=["store", "brand"], name="idx_product_store_brand"),
            models.Index(fields=["store", "is_active"], name="idx_product_store_active"),
            models.Index(fields=["store", "is_featured"], name="idx_product_featured"),
            models.Index(fields=["store", "price"], name="idx_product_price"),
            models.Index(fields=["store", "created_at"], name="idx_product_created"),
            models.Index(fields=["sku"], name="idx_product_sku"),
        ]
        unique_together = [("store", "sku")]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(self.name)
            base_slug = self.slug
            counter = 1
            while Product.objects.filter(
                store=self.store, slug=self.slug
            ).exclude(pk=self.pk).exists():
                self.slug = f"{base_slug}-{counter}"
                counter += 1
        super().save(*args, **kwargs)

    @property
    def min_price(self) -> float:
        """Get the lowest price across all active variants."""
        variants = self.variants.filter(is_active=True)
        if variants.exists():
            return float(variants.order_by("price").first().price)
        return float(self.price)

    @property
    def max_price(self) -> float:
        """Get the highest price across all active variants."""
        variants = self.variants.filter(is_active=True)
        if variants.exists():
            return float(variants.order_by("-price").first().price)
        return float(self.price)

    @property
    def total_stock(self) -> int:
        """Total available stock across all variants."""
        return sum(
            v.inventory.available_quantity for v in self.variants.filter(is_active=True)
            if hasattr(v, "inventory")
        )

    @property
    def primary_image(self) -> str | None:
        """Get the primary image URL."""
        img = self.images.filter(is_primary=True).first()
        if img:
            return img.image.url
        img = self.images.first()
        return img.image.url if img else None


# =============================================================================
# Product Variant
# =============================================================================
class ProductVariant(TenantModel):
    """
    A specific variant of a product (e.g., "Red / Large").
    Has its own SKU, price, and inventory.

    attributes is a JSON field storing variant-specific options:
    {"color": "Red", "size": "L", "material": "Cotton"}
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="variants",
    )
    name = models.CharField(
        _("variant name"),
        max_length=255,
        help_text=_('e.g., "Red / Large" or "500ml"'),
    )
    sku = models.CharField(max_length=100)
    price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        validators=[MinValueValidator(0)],
        help_text=_("Variant-specific price. Overrides product base price."),
    )
    compare_at_price = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        null=True,
        blank=True,
    )
    weight = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    attributes = models.JSONField(
        default=dict,
        blank=True,
        help_text=_('JSON attributes: {"color": "Red", "size": "L"}'),
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("product variant")
        verbose_name_plural = _("product variants")
        ordering = ["name"]
        indexes = [
            models.Index(fields=["product", "is_active"], name="idx_variant_product"),
            models.Index(fields=["sku"], name="idx_variant_sku"),
        ]
        unique_together = [("product", "sku")]

    def __str__(self) -> str:
        return f"{self.product.name} - {self.name}"

    @property
    def stock_quantity(self) -> int:
        """Get available stock from the inventory record."""
        if hasattr(self, "inventory"):
            return self.inventory.available_quantity
        return 0

    @property
    def in_stock(self) -> bool:
        return self.stock_quantity > 0


# =============================================================================
# Product Image
# =============================================================================
class ProductImage(TenantModel):
    """Product images with ordering and primary flag."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(upload_to="products/%Y/%m/")
    alt_text = models.CharField(max_length=255, blank=True, default="")
    sort_order = models.IntegerField(default=0)
    is_primary = models.BooleanField(
        default=False,
        help_text=_("Only one image should be primary."),
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("product image")
        verbose_name_plural = _("product images")
        ordering = ["sort_order", "created_at"]
        indexes = [
            models.Index(fields=["product", "is_primary"], name="idx_image_product_primary"),
        ]

    def __str__(self) -> str:
        return f"Image for {self.product.name}"

    def save(self, *args, **kwargs) -> None:
        # Ensure only one primary image per product
        if self.is_primary:
            ProductImage.objects.filter(
                product=self.product, is_primary=True
            ).exclude(pk=self.pk).update(is_primary=False)
        super().save(*args, **kwargs)


# =============================================================================
# Inventory
# =============================================================================
class Inventory(TenantModel):
    """
    Tracks stock levels for a product variant.
    One-to-one with ProductVariant.

    Fields:
    - quantity: total physical stock
    - reserved: stock reserved by pending orders (not yet shipped)
    - available = quantity - reserved
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    variant = models.OneToOneField(
        ProductVariant,
        on_delete=models.CASCADE,
        related_name="inventory",
    )
    quantity = models.PositiveIntegerField(
        default=0,
        help_text=_("Total physical stock."),
    )
    reserved = models.PositiveIntegerField(
        default=0,
        help_text=_("Stock reserved by pending orders."),
    )
    low_stock_threshold = models.PositiveIntegerField(
        default=5,
        help_text=_("Alert when stock falls below this level."),
    )
    allow_backorder = models.BooleanField(
        default=False,
        help_text=_("Allow orders even when out of stock."),
    )
    last_restocked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("inventory")
        verbose_name_plural = _("inventories")
        indexes = [
            models.Index(fields=["variant"], name="idx_inventory_variant"),
        ]

    def __str__(self) -> str:
        return f"Inventory: {self.variant.name} ({self.available_quantity} available)"

    @property
    def available_quantity(self) -> int:
        """Stock available for new orders = quantity - reserved."""
        return max(0, self.quantity - self.reserved)

    @property
    def is_in_stock(self) -> bool:
        return self.available_quantity > 0 or self.allow_backorder

    @property
    def is_low_stock(self) -> bool:
        return self.available_quantity <= self.low_stock_threshold

    def reserve(self, qty: int) -> bool:
        """Reserve stock for an order. Returns True if successful."""
        if self.available_quantity >= qty:
            self.reserved += qty
            self.save(update_fields=["reserved", "updated_at"])
            return True
        return False

    def release(self, qty: int) -> None:
        """Release reserved stock (e.g., order cancelled)."""
        self.reserved = max(0, self.reserved - qty)
        self.save(update_fields=["reserved", "updated_at"])

    def deduct(self, qty: int) -> bool:
        """Deduct stock after successful order. Returns True if successful."""
        if self.quantity >= qty:
            self.quantity -= qty
            self.reserved = max(0, self.reserved - qty)
            self.save(update_fields=["quantity", "reserved", "updated_at"])
            return True
        return False

    def restock(self, qty: int) -> None:
        """Add stock from a restock shipment."""
        from django.utils import timezone
        self.quantity += qty
        self.last_restocked_at = timezone.now()
        self.save(update_fields=["quantity", "last_restocked_at", "updated_at"])
