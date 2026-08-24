"""
Review and ReviewVote models.

Design decisions:
- One review per user per product (enforced via unique_together).
- is_verified is auto-set if the user has a delivered Order containing the product.
- is_approved requires manual moderation (staff can approve/reject).
- ReviewVote tracks helpful/not-helpful to surface quality reviews.
"""
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.stores.base import TenantModel


class Review(TenantModel):
    """Product review with star rating."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    product = models.ForeignKey(
        "products.Product",
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    order_item = models.ForeignKey(
        "orders.OrderItem",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviews",
        help_text=_("Link to the order item if this is a verified purchase."),
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)],
        help_text=_("Star rating from 1 to 5."),
    )
    title = models.CharField(max_length=255, blank=True, default="")
    body = models.TextField()
    is_approved = models.BooleanField(
        default=False,
        help_text=_("Staff must approve before review is public."),
    )
    is_verified = models.BooleanField(
        default=False,
        help_text=_("Auto-set if user purchased this product."),
    )
    helpful_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = _("review")
        verbose_name_plural = _("reviews")
        ordering = ["-created_at"]
        unique_together = [("product", "user")]
        indexes = [
            models.Index(fields=["product", "is_approved"], name="idx_review_product_approved"),
            models.Index(fields=["user"], name="idx_review_user"),
            models.Index(fields=["rating"], name="idx_review_rating"),
            models.Index(fields=["created_at"], name="idx_review_created"),
        ]

    def __str__(self) -> str:
        return f"{self.user.email} - {self.product.name} ({self.rating}★)"

    def save(self, *args, **kwargs):
        # Auto-detect verified purchase
        if not self.is_verified and self.order_item:
            from apps.orders.models import Order
            if self.order_item.order.status in (
                Order.Status.CONFIRMED,
                Order.Status.PROCESSING,
                Order.Status.SHIPPED,
                Order.Status.DELIVERED,
            ):
                self.is_verified = True
        super().save(*args, **kwargs)


class ReviewVote(TenantModel):
    """Helpful / Not Helpful vote on a review."""

    class VoteType(models.TextChoices):
        HELPFUL = "helpful", _("Helpful")
        NOT_HELPFUL = "not_helpful", _("Not Helpful")

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    review = models.ForeignKey(
        Review,
        on_delete=models.CASCADE,
        related_name="votes",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="review_votes",
    )
    vote_type = models.CharField(max_length=20, choices=VoteType.choices)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("review vote")
        verbose_name_plural = _("review votes")
        unique_together = [("review", "user")]
        indexes = [
            models.Index(fields=["review"], name="idx_vote_review"),
        ]

    def __str__(self) -> str:
        return f"{self.user.email} → {self.review.id} ({self.vote_type})"
