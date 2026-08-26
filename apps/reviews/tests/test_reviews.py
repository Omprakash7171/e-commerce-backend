"""
Tests for Reviews and Ratings.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.products.tests.factories import ProductFactory
from apps.stores.tests.factories import StoreFactory, StoreMemberFactory
from apps.users.tests.factories import StoreOwnerFactory, UserFactory

from ..models import Review
from .factories import ReviewFactory

User = get_user_model()


class ReviewCRUDTest(TestCase):
    """Tests for review CRUD operations."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="review-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.user = UserFactory(email="customer@example.com", password="pass1234")
        StoreMemberFactory(store=self.store, user=self.user, role="viewer")

        self.product = ProductFactory(store=self.store, slug="review-product")
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

    def test_create_review(self):
        """Test creating a review."""
        data = {
            "product": str(self.product.id),
            "rating": 5,
            "title": "Great product!",
            "body": "Really loved this product. Highly recommend.",
        }
        response = self.client.post("/api/v1/reviews/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Review.objects.count(), 1)

    def test_create_review_defaults_to_unapproved(self):
        """Test that new reviews default to not approved."""
        data = {
            "product": str(self.product.id),
            "rating": 4,
            "body": "Good product.",
        }
        self.client.post("/api/v1/reviews/", data, format="json")
        review = Review.objects.first()
        self.assertFalse(review.is_approved)

    def test_cannot_duplicate_review(self):
        """Test that a user cannot review the same product twice."""
        ReviewFactory(store=self.store, product=self.product, user=self.user)
        data = {
            "product": str(self.product.id),
            "rating": 3,
            "body": "Another review.",
        }
        response = self.client.post("/api/v1/reviews/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_list_approved_reviews_only(self):
        """Test that non-staff users only see approved reviews."""
        ReviewFactory(store=self.store, product=self.product, user=self.owner, is_approved=True)
        ReviewFactory(store=self.store, product=self.product, user=self.owner, is_approved=False, title="Unapproved")

        response = self.client.get("/api/v1/reviews/")
        self.assertEqual(len(response.data["results"]), 1)

    def test_list_all_reviews_as_staff(self):
        """Test that staff can see all reviews including unapproved."""
        ReviewFactory(store=self.store, product=self.product, user=self.owner, is_approved=True)
        ReviewFactory(store=self.store, product=self.product, user=self.user, is_approved=False)

        self.client.force_authenticate(user=self.owner)
        response = self.client.get("/api/v1/reviews/")
        self.assertEqual(len(response.data["results"]), 2)

    def test_filter_reviews_by_product(self):
        """Test filtering reviews by product."""
        product2 = ProductFactory(store=self.store, slug="product-2")
        ReviewFactory(store=self.store, product=self.product, user=self.user)
        ReviewFactory(store=self.store, product=product2, user=self.user)

        response = self.client.get(f"/api/v1/reviews/?product={self.product.id}")
        self.assertEqual(len(response.data["results"]), 1)

    def test_delete_own_review(self):
        """Test that a user can delete their own review."""
        review = ReviewFactory(store=self.store, product=self.product, user=self.user)
        response = self.client.delete(f"/api/v1/reviews/{review.id}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Review.objects.count(), 0)


class ReviewModerationTest(TestCase):
    """Tests for review moderation."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="mod-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.user = UserFactory(email="customer@example.com", password="pass1234")

        self.product = ProductFactory(store=self.store, slug="mod-product")
        self.review = ReviewFactory(
            store=self.store, product=self.product, user=self.user, is_approved=False
        )
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

    def test_approve_review(self):
        """Test approving a review."""
        response = self.client.post(
            f"/api/v1/reviews/{self.review.id}/moderate/",
            {"is_approved": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.review.refresh_from_db()
        self.assertTrue(self.review.is_approved)

    def test_reject_review(self):
        """Test rejecting a review."""
        self.review.is_approved = True
        self.review.save()
        response = self.client.post(
            f"/api/v1/reviews/{self.review.id}/moderate/",
            {"is_approved": False},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.review.refresh_from_db()
        self.assertFalse(self.review.is_approved)

    def test_non_staff_cannot_moderate(self):
        """Test that non-staff users cannot moderate reviews."""
        user = UserFactory(email="other@example.com", password="pass1234")
        StoreMemberFactory(store=self.store, user=user, role="viewer")
        self.client.force_authenticate(user=user)
        response = self.client.post(
            f"/api/v1/reviews/{self.review.id}/moderate/",
            {"is_approved": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class ReviewVoteTest(TestCase):
    """Tests for helpful/not-helpful voting."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="vote-test-store")
        self.user = UserFactory(email="voter@example.com", password="pass1234")
        StoreMemberFactory(store=self.store, user=self.user, role="viewer")
        self.product = ProductFactory(store=self.store, slug="vote-product")
        self.review = ReviewFactory(store=self.store, product=self.product, user=self.owner)
        self.client.force_authenticate(user=self.user)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

    def test_vote_helpful(self):
        response = self.client.post(
            f"/api/v1/reviews/{self.review.id}/vote/",
            {"vote_type": "helpful"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["helpful_count"], 1)

    def test_change_vote(self):
        """Test changing a vote updates the count."""
        self.client.post(
            f"/api/v1/reviews/{self.review.id}/vote/",
            {"vote_type": "helpful"},
            format="json",
        )
        response = self.client.post(
            f"/api/v1/reviews/{self.review.id}/vote/",
            {"vote_type": "not_helpful"},
            format="json",
        )
        self.assertEqual(response.data["helpful_count"], 0)

    def test_rating_summary(self):
        """Test getting product rating summary."""
        ReviewFactory(store=self.store, product=self.product, user=self.user, rating=4)
        response = self.client.get(f"/api/v1/reviews/product/{self.product.id}/rating/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["total_reviews"], 2)

    def test_my_reviews(self):
        """Test getting current user's reviews."""
        ReviewFactory(store=self.store, product=self.product, user=self.user)
        response = self.client.get("/api/v1/reviews/my-reviews/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
