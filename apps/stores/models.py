"""
Store and StoreMember models — the multi-tenant core.

Design decisions:
- Store is the tenant. Every tenant-scoped model has a FK to Store.
- StoreMember is the junction between User and Store with role context.
- Slug is used for URL-friendly store identification (e.g., my-store.mydomain.com).
- StoreConfig is a key-value store for per-store settings (theme, tax rates, etc.).
"""
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _


class StoreManager(models.Manager["Store"]):
    """Custom manager for Store."""

    def active(self) -> models.QuerySet["Store"]:
        return self.filter(is_active=True, is_verified=True)


class Store(models.Model):
    """
    A Store represents a single tenant in the SaaS platform.
    Each store is owned by a StoreOwner and can have multiple members.
    """

    class Status(models.TextChoices):
        ACTIVE = "active", _("Active")
        SUSPENDED = "suspended", _("Suspended")
        PENDING = "pending", _("Pending Verification")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(
        _("store name"),
        max_length=255,
    )
    slug = models.SlugField(
        _("store slug"),
        max_length=255,
        unique=True,
        db_index=True,
        help_text=_("URL-friendly identifier. Auto-generated from name if blank."),
    )
    description = models.TextField(
        _("description"),
        blank=True,
        default="",
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_stores",
        help_text=_("The user who owns this store."),
    )
    logo = models.ImageField(
        _("logo"),
        upload_to="stores/logos/%Y/%m/",
        blank=True,
        null=True,
    )
    domain = models.CharField(
        _("custom domain"),
        max_length=255,
        blank=True,
        null=True,
        unique=True,
        help_text=_("Custom domain for the store (e.g., shop.example.com)."),
    )
    email = models.EmailField(
        _("store contact email"),
        blank=True,
    )
    phone = models.CharField(
        _("store phone"),
        max_length=20,
        blank=True,
    )
    address = models.TextField(
        _("address"),
        blank=True,
    )
    status = models.CharField(
        _("status"),
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    is_active = models.BooleanField(_("is active"), default=True)
    is_verified = models.BooleanField(
        _("is verified"),
        default=False,
        help_text=_("Admin-verified stores can appear in the marketplace."),
    )
    currency = models.CharField(
        _("currency"),
        max_length=3,
        default="USD",
        help_text=_("ISO 4217 currency code."),
    )
    timezone = models.CharField(
        _("timezone"),
        max_length=50,
        default="UTC",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = StoreManager()

    class Meta:
        verbose_name = _("store")
        verbose_name_plural = _("stores")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["slug"], name="idx_store_slug"),
            models.Index(fields=["owner"], name="idx_store_owner"),
            models.Index(fields=["status"], name="idx_store_status"),
            models.Index(fields=["is_active", "is_verified"], name="idx_store_active_verified"),
            models.Index(fields=["created_at"], name="idx_store_created"),
        ]

    def __str__(self) -> str:
        return self.name

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = slugify(self.name)
            # Ensure uniqueness
            base_slug = self.slug
            counter = 1
            while Store.objects.filter(slug=self.slug).exclude(pk=self.pk).exists():
                self.slug = f"{base_slug}-{counter}"
                counter += 1
        super().save(*args, **kwargs)

    def clean(self) -> None:
        super().clean()
        if self.domain:
            self.domain = self.domain.lower().strip()

    @property
    def member_count(self) -> int:
        return self.members.filter(is_active=True).count()

    @property
    def is_store_owner(self) -> None:
        """Check if a given user is the owner of this store."""
        # This is used as a utility — actual checks done in permissions
        return self.owner


class StoreMember(models.Model):
    """
    Junction model linking Users to Stores with a role context.

    Why not just use User.role?
    - User.role is global (e.g., Admin, Customer)
    - StoreMember.role is store-specific (e.g., 'manager', 'viewer')
    - A user can be 'manager' in Store A and 'viewer' in Store B
    """

    class Role(models.TextChoices):
        OWNER = "owner", _("Owner")
        MANAGER = "manager", _("Manager")
        STAFF = "staff", _("Staff")
        VIEWER = "viewer", _("Viewer")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name="members",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="store_memberships",
    )
    role = models.CharField(
        _("role"),
        max_length=20,
        choices=Role.choices,
        default=Role.STAFF,
    )
    is_active = models.BooleanField(_("is active"), default=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("store member")
        verbose_name_plural = _("store members")
        unique_together = [("store", "user")]
        ordering = ["-joined_at"]
        indexes = [
            models.Index(fields=["store", "user"], name="idx_member_store_user"),
            models.Index(fields=["user"], name="idx_member_user"),
            models.Index(fields=["role"], name="idx_member_role"),
        ]

    def __str__(self) -> str:
        return f"{self.user.email} - {self.store.name} ({self.role})"

    def clean(self) -> None:
        super().clean()
        # Prevent adding the owner as a member with a different role
        if self.role == self.Role.OWNER and self.store.owner != self.user:
            raise ValidationError(
                {"role": "Only the store owner can have the OWNER role."}
            )


class StoreConfig(models.Model):
    """
    Key-value store for per-store configuration.
    Flexible schema for settings like theme, tax rates, shipping rules.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name="configs",
    )
    key = models.CharField(
        _("configuration key"),
        max_length=100,
        help_text=_("e.g., 'tax_rate', 'theme_color', 'shipping_enabled'"),
    )
    value = models.JSONField(
        _("configuration value"),
        help_text=_("Stored as JSON for flexibility (strings, numbers, booleans, objects)."),
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("store configuration")
        verbose_name_plural = _("store configurations")
        unique_together = [("store", "key")]
        indexes = [
            models.Index(fields=["store", "key"], name="idx_config_store_key"),
        ]

    def __str__(self) -> str:
        return f"{self.store.name} - {self.key}"
