"""
Views for Reviews: CRUD, moderation, voting, and rating summary.
"""
import logging

from django.db.models import Avg, Count, Q
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.stores.base import TenantViewSet
from apps.stores.permissions import IsStoreManagerOrAbove

from .models import Review, ReviewVote
from .serializers import (
    ProductRatingSummary,
    ReviewCreateSerializer,
    ReviewListSerializer,
    ReviewModerationSerializer,
    ReviewVoteSerializer,
)

logger = logging.getLogger("apps.reviews")


class ReviewViewSet(TenantViewSet):
    """
    CRUD for reviews.

    - GET    /reviews/             → List approved reviews
    - POST   /reviews/             → Create a review
    - GET    /reviews/{id}/        → Review detail
    - DELETE /reviews/{id}/        → Delete own review
    - POST   /reviews/{id}/vote/   → Vote helpful/not-helpful
    - POST   /reviews/{id}/moderate/ → Approve/reject (staff)
    """

    def get_serializer_class(self):
        if self.action == "create":
            return ReviewCreateSerializer
        return ReviewListSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [permissions.AllowAny()]
        if self.action == "moderate":
            return [IsStoreManagerOrAbove()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        qs = Review.objects.filter(store=self.request.store).select_related(
            "user", "product", "order_item"
        ).prefetch_related("votes")

        # Non-staff users only see approved reviews
        user = self.request.user
        if not (user.is_authenticated and (user.is_staff or user.is_admin_role)):
            qs = qs.filter(is_approved=True)

        # Filter by product
        product_id = self.request.query_params.get("product")
        if product_id:
            qs = qs.filter(product_id=product_id)

        # Filter by rating
        rating = self.request.query_params.get("rating")
        if rating:
            qs = qs.filter(rating=rating)

        # Filter verified purchases only
        verified_only = self.request.query_params.get("verified")
        if verified_only == "true":
            qs = qs.filter(is_verified=True)

        return qs

    def perform_create(self, serializer):
        serializer.save(store=self.request.store)

    @action(detail=True, methods=["post"])
    def vote(self, request, pk=None):
        """Vote helpful or not-helpful on a review."""
        review = self.get_object()
        serializer = ReviewVoteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        vote_type = serializer.validated_data["vote_type"]

        vote, created = ReviewVote.objects.update_or_create(
            review=review,
            user=request.user,
            defaults={"vote_type": vote_type},
        )

        # Update helpful_count
        helpful_count = ReviewVote.objects.filter(
            review=review, vote_type=ReviewVote.VoteType.HELPFUL
        ).count()
        review.helpful_count = helpful_count
        review.save(update_fields=["helpful_count"])

        return Response({
            "success": True,
            "vote_type": vote_type,
            "helpful_count": helpful_count,
        })

    @action(detail=True, methods=["post"], permission_classes=[IsStoreManagerOrAbove])
    def moderate(self, request, pk=None):
        """Approve or reject a review."""
        review = self.get_object()
        serializer = ReviewModerationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        review.is_approved = serializer.validated_data["is_approved"]
        review.save(update_fields=["is_approved", "updated_at"])

        return Response({
            "success": True,
            "is_approved": review.is_approved,
        })

    @action(detail=False, methods=["get"], url_path="my-reviews", permission_classes=[permissions.IsAuthenticated])
    def my_reviews(self, request):
        """Get the current user's reviews across all products."""
        reviews = Review.objects.filter(
            user=request.user,
            store=request.store,
        ).select_related("product")
        serializer = ReviewListSerializer(reviews, many=True)
        return Response(serializer.data)


class ProductRatingView(APIView):
    """
    Get aggregated rating summary for a product.
    Public endpoint.
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request, product_id=None):
        from apps.products.models import Product

        try:
            product = Product.objects.get(id=product_id)
        except Product.DoesNotExist:
            return Response(
                {"success": False, "error": {"code": "not_found", "message": "Product not found."}},
                status=status.HTTP_404_NOT_FOUND,
            )

        reviews = Review.objects.filter(
            product=product,
            is_approved=True,
        )

        stats = reviews.aggregate(
            average_rating=Avg("rating"),
            total_reviews=Count("id"),
        )

        # Rating distribution
        distribution = {}
        for i in range(1, 6):
            distribution[str(i)] = reviews.filter(rating=i).count()

        return Response({
            "success": True,
            "data": {
                "product_id": str(product.id),
                "average_rating": round(stats["average_rating"] or 0, 1),
                "total_reviews": stats["total_reviews"],
                "distribution": distribution,
            },
        })
