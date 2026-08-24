"""
Serializers for Reviews with rating aggregation.
"""
from django.db.models import Avg, Count
from rest_framework import serializers

from .models import Review, ReviewVote


class ReviewVoteSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReviewVote
        fields = ["id", "vote_type", "created_at"]
        read_only_fields = ["id", "created_at"]


class ReviewListSerializer(serializers.ModelSerializer):
    """Serializer for listing reviews."""

    user_email = serializers.EmailField(source="user.email", read_only=True)
    user_name = serializers.SerializerMethodField()
    vote_summary = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = [
            "id",
            "product",
            "user",
            "user_email",
            "user_name",
            "rating",
            "title",
            "body",
            "is_approved",
            "is_verified",
            "helpful_count",
            "vote_summary",
            "created_at",
        ]

    def get_user_name(self, obj) -> str:
        return obj.user.full_name or obj.user.email.split("@")[0]

    def get_vote_summary(self, obj) -> dict:
        votes = obj.votes.all()
        return {
            "helpful": votes.filter(vote_type=ReviewVote.VoteType.HELPFUL).count(),
            "not_helpful": votes.filter(vote_type=ReviewVote.VoteType.NOT_HELPFUL).count(),
        }


class ReviewCreateSerializer(serializers.ModelSerializer):
    """Serializer for creating a review."""

    class Meta:
        model = Review
        fields = ["product", "order_item", "rating", "title", "body"]

    def validate(self, attrs):
        user = self.context["request"].user
        product = attrs["product"]

        # Check if user already reviewed this product
        if Review.objects.filter(product=product, user=user).exists():
            raise serializers.ValidationError(
                {"product": "You have already reviewed this product."}
            )

        # Check if order_item belongs to this user and product
        order_item = attrs.get("order_item")
        if order_item:
            if order_item.variant.product != product:
                raise serializers.ValidationError(
                    {"order_item": "This order item does not belong to this product."}
                )

        return attrs

    def create(self, validated_data):
        validated_data["user"] = self.context["request"].user
        validated_data["store"] = self.context["request"].store
        return super().create(validated_data)


class ProductRatingSummary(serializers.Serializer):
    """Aggregated rating summary for a product."""

    average_rating = serializers.FloatField()
    total_reviews = serializers.IntegerField()
    rating_distribution = serializers.DictField()


class ReviewModerationSerializer(serializers.Serializer):
    """For staff to approve/reject reviews."""

    is_approved = serializers.BooleanField()
