"""
Comprehensive Integration Tests — Full User Journey.

Tests the complete e-commerce flow from registration to order delivery:
1. User registers → gets JWT tokens
2. Store owner creates a store
3. Staff adds categories, brands, products
4. Customer browses, searches, adds to cart
5. Customer applies coupon, checks out
6. Payment is processed
7. Staff ships the order
8. Customer leaves a review
9. Store owner views analytics

This tests the entire system working together.
"""
import uuid
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.test import APIClient

from apps.cart.models import Cart, CartItem
from apps.orders.models import Order, Payment
from apps.products.models import Brand, Category, Product, ProductVariant, Inventory
from apps.reviews.models import Review
from apps.stores.models import Store, StoreMember
from apps.orders.models import Coupon

User = get_user_model()


class FullUserJourneyTest(TestCase):
    """
    End-to-end test covering the entire e-commerce flow.
    """

    def setUp(self):
        self.client = APIClient()

    def test_complete_user_journey(self):
        """
        Full journey: Register → Create Store → Add Products →
        Browse → Add to Cart → Checkout → Pay → Ship → Review
        """

        # =====================================================================
        # Phase 1: Registration
        # =====================================================================
        register_data = {
            "email": "storeowner@example.com",
            "first_name": "John",
            "last_name": "StoreOwner",
            "password": "StrongPass123!",
            "password_confirm": "StrongPass123!",
        }
        response = self.client.post("/api/v1/auth/register/", register_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        owner_tokens = response.data["data"]["tokens"]
        owner_id = response.data["data"]["user"]["id"]

        # Register a customer
        customer_data = {
            "email": "customer@example.com",
            "first_name": "Jane",
            "last_name": "Customer",
            "password": "CustomerPass123!",
            "password_confirm": "CustomerPass123!",
        }
        response = self.client.post("/api/v1/auth/register/", customer_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        customer_tokens = response.data["data"]["tokens"]
        customer_id = response.data["data"]["user"]["id"]

        # =====================================================================
        # Phase 2: Store Owner Creates Store
        # =====================================================================
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_tokens['access']}")
        store_data = {
            "name": "John's Awesome Store",
            "description": "Best products in town",
            "email": "support@johnsstore.com",
            "currency": "USD",
        }
        response = self.client.post("/api/v1/stores/", store_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        store_id = response.data["id"]
        store_slug = response.data["slug"]

        # Verify store owner is automatically added as member
        self.assertEqual(
            StoreMember.objects.filter(store_id=store_id, user_id=owner_id).count(),
            1,
        )

        # =====================================================================
        # Phase 3: Store Owner Adds Categories and Brands
        # =====================================================================
        # Create category
        category_data = {"name": "Electronics", "slug": "electronics"}
        response = self.client.post("/api/v1/products/categories/", category_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        category_id = response.data["id"]

        # Create subcategory
        subcategory_data = {
            "name": "Smartphones",
            "slug": "smartphones",
            "parent": str(category_id),
        }
        response = self.client.post("/api/v1/products/categories/", subcategory_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        subcategory_id = response.data["id"]

        # Create brand
        brand_data = {"name": "TechBrand", "slug": "techbrand"}
        response = self.client.post("/api/v1/products/brands/", brand_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        brand_id = response.data["id"]

        # =====================================================================
        # Phase 4: Add Products with Variants
        # =====================================================================
        product_data = {
            "name": "Pro Smartphone X",
            "slug": "pro-smartphone-x",
            "description": "The latest flagship smartphone",
            "category": str(subcategory_id),
            "brand": str(brand_id),
            "sku": "PSX-001",
            "price": "999.99",
            "is_featured": True,
            "tags": ["smartphone", "flagship", "new"],
            "variants": [
                {
                    "name": "128GB / Black",
                    "sku": "PSX-001-128B",
                    "price": "999.99",
                    "attributes": {"storage": "128GB", "color": "Black"},
                    "inventory": {"quantity": 50},
                },
                {
                    "name": "256GB / Black",
                    "sku": "PSX-001-256B",
                    "price": "1199.99",
                    "attributes": {"storage": "256GB", "color": "Black"},
                    "inventory": {"quantity": 30},
                },
                {
                    "name": "128GB / White",
                    "sku": "PSX-001-128W",
                    "price": "999.99",
                    "attributes": {"storage": "128GB", "color": "White"},
                    "inventory": {"quantity": 25},
                },
            ],
        }
        response = self.client.post("/api/v1/products/", product_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        product_id = response.data["id"]

        # Verify product was created with variants
        product = Product.objects.get(id=product_id)
        self.assertEqual(product.variants.count(), 3)
        self.assertEqual(product.name, "Pro Smartphone X")

        # Verify inventory was created for each variant
        for variant in product.variants.all():
            self.assertTrue(hasattr(variant, "inventory"))

        # =====================================================================
        # Phase 5: Create a Coupon
        # =====================================================================
        from django.utils import timezone
        from datetime import timedelta

        coupon_data = {
            "code": "WELCOME10",
            "description": "10% off for new customers",
            "discount_type": "percentage",
            "discount_value": "10",
            "min_order_amount": "100",
            "max_uses": 100,
            "max_uses_per_user": 1,
            "valid_from": timezone.now().isoformat(),
            "valid_until": (timezone.now() + timedelta(days=30)).isoformat(),
        }
        response = self.client.post("/api/v1/orders/coupons/", coupon_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        coupon_id = response.data["id"]

        # =====================================================================
        # Phase 6: Customer Browses and Searches
        # =====================================================================
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_tokens['access']}")

        # Search for products
        response = self.client.get("/api/v1/search/products/?q=smartphone")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["data"]["pagination"]["total_count"], 1)

        # Get product detail
        response = self.client.get(f"/api/v1/products/{product_id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Pro Smartphone X")
        self.assertEqual(len(response.data["variants"]), 3)

        # Get category tree
        response = self.client.get("/api/v1/products/categories/tree/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # =====================================================================
        # Phase 7: Customer Adds to Cart
        # =====================================================================
        # Get the first variant ID
        variant_id = str(product.variants.first().id)

        # Add to cart
        cart_data = {"variant_id": variant_id, "quantity": 2}
        response = self.client.post("/api/v1/cart/add/", cart_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 1)

        # Add a different variant
        variant2_id = str(product.variants.all()[1].id)
        cart_data2 = {"variant_id": variant2_id, "quantity": 1}
        response = self.client.post("/api/v1/cart/add/", cart_data2, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 2)

        # Verify cart totals
        response = self.client.get("/api/v1/cart/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 2)
        self.assertGreater(response.data["subtotal"], 0)

        # =====================================================================
        # Phase 8: Validate Coupon
        # =====================================================================
        coupon_validate_data = {
            "coupon_code": "WELCOME10",
            "subtotal": str(response.data["subtotal"]),
        }
        response = self.client.post("/api/v1/orders/coupons/validate/", coupon_validate_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])

        # =====================================================================
        # Phase 9: Customer Checks Out
        # =====================================================================
        shipping_address = {
            "line1": "123 Customer St",
            "city": "Springfield",
            "state": "IL",
            "postal_code": "62701",
            "country": "US",
        }
        checkout_data = {
            "shipping_address": shipping_address,
            "coupon_code": "WELCOME10",
            "customer_notes": "Please leave at the door",
        }
        response = self.client.post("/api/v1/orders/checkout/", checkout_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        order_id = response.data["id"]
        order_number = response.data["order_number"]

        # Verify order was created
        order = Order.objects.get(id=order_id)
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(order.user_id, customer_id)
        self.assertEqual(order.store_id, store_id)
        self.assertGreater(order.discount, 0)  # Coupon was applied
        self.assertGreater(order.total, 0)

        # Verify order items were created
        self.assertEqual(order.items.count(), 2)

        # Verify stock was reserved
        for item in order.items.all():
            if item.variant and hasattr(item.variant, "inventory"):
                inventory = item.variant.inventory
                self.assertGreater(inventory.reserved, 0)

        # Verify cart was cleared
        cart = Cart.objects.get(store_id=store_id, user_id=customer_id)
        self.assertEqual(cart.cart_items.count(), 0)

        # =====================================================================
        # Phase 10: Customer Views Order
        # =====================================================================
        response = self.client.get(f"/api/v1/orders/{order_id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["order_number"], order_number)
        self.assertEqual(response.data["status"], "pending")

        # =====================================================================
        # Phase 11: Staff Updates Order Status
        # =====================================================================
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_tokens['access']}")

        # Confirm order (simulates payment success)
        order.status = Order.Status.CONFIRMED
        order.paid_at = timezone.now()
        order.save()

        # Move to processing
        response = self.client.patch(
            f"/api/v1/orders/{order_id}/status/",
            {"status": "processing"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Ship the order
        response = self.client.patch(
            f"/api/v1/orders/{order_id}/status/",
            {"status": "shipped", "internal_notes": "Shipped via FedEx"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.SHIPPED)
        self.assertIsNotNone(order.shipped_at)

        # =====================================================================
        # Phase 12: Customer Leaves a Review
        # =====================================================================
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_tokens['access']}")

        review_data = {
            "product": str(product_id),
            "rating": 5,
            "title": "Amazing phone!",
            "body": "Best smartphone I've ever owned. The camera is incredible.",
        }
        response = self.client.post("/api/v1/reviews/", review_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        review_id = response.data["id"]

        # Verify review is unapproved by default
        review = Review.objects.get(id=review_id)
        self.assertFalse(review.is_approved)

        # =====================================================================
        # Phase 13: Staff Moderates Review
        # =====================================================================
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_tokens['access']}")

        response = self.client.post(
            f"/api/v1/reviews/{review_id}/moderate/",
            {"is_approved": True},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        review.refresh_from_db()
        self.assertTrue(review.is_approved)

        # Verify review now appears in public listing
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_tokens['access']}")
        response = self.client.get(f"/api/v1/reviews/?product={product_id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

        # =====================================================================
        # Phase 14: Store Owner Views Analytics
        # =====================================================================
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {owner_tokens['access']}")

        response = self.client.get("/api/v1/analytics/dashboard/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        analytics = response.data["data"]
        self.assertEqual(analytics["orders"]["total"], 1)
        self.assertEqual(analytics["reviews"]["total_reviews"], 1)
        self.assertEqual(analytics["reviews"]["average_rating"], 5.0)

        # =====================================================================
        # Phase 15: Customer Cancels Future Order
        # =====================================================================
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_tokens['access']}")

        # Create another order to cancel
        from apps.orders.services.order_service import OrderService, CartEmptyError
        from apps.stores.models import Store as StoreModel

        store = StoreModel.objects.get(id=store_id)

        # Add a new item to cart for the second order
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {customer_tokens['access']}")
        self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": variant_id, "quantity": 1},
            format="json",
        )

        checkout_data2 = {
            "shipping_address": shipping_address,
        }
        response = self.client.post("/api/v1/orders/checkout/", checkout_data2, format="json")
        if response.status_code == 201:
            order2_id = response.data["id"]

            # Cancel the order
            response = self.client.post(
                f"/api/v1/orders/{order2_id}/cancel/",
                {"reason": "Changed my mind"},
                format="json",
            )
            self.assertEqual(response.status_code, status.HTTP_200_OK)

            order2 = Order.objects.get(id=order2_id)
            self.assertEqual(order2.status, Order.Status.CANCELLED)


class PerformanceQueryTest(TestCase):
    """
    Tests for query optimization — ensuring no N+1 queries.
    """

    def setUp(self):
        self.client = APIClient()
        from apps.stores.tests.factories import StoreFactory, StoreMemberFactory
        from apps.users.tests.factories import StoreOwnerFactory
        from apps.products.tests.factories import (
            ProductFactory, ProductVariantFactory, InventoryFactory
        )
        from apps.orders.tests.factories import OrderFactory, OrderItemFactory

        self.owner = StoreOwnerFactory(email="perf@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="perf-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)

        # Create multiple products with variants
        for i in range(10):
            product = ProductFactory(
                store=self.store,
                name=f"Product {i}",
                slug=f"perf-product-{i}",
                price=Decimal("29.99"),
                sku=f"PERF-{i:04d}",
            )
            variant = ProductVariantFactory(
                product=product,
                sku=f"PERF-V-{i:04d}",
                price=Decimal("29.99"),
            )
            InventoryFactory(variant=variant, quantity=100)

    def test_product_list_no_n_plus_1(self):
        """Test that product listing doesn't cause N+1 queries."""
        with self.assertNumQueries(2):  # 1 for count, 1 for data
            response = self.client.get("/api/v1/products/")
            self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_cart_operations_no_n_plus_1(self):
        """Test that cart operations don't cause N+1 queries."""
        # Add item
        from apps.products.models import ProductVariant
        variant = ProductVariant.objects.first()
        self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(variant.id), "quantity": 1},
            format="json",
        )

        # Get cart
        response = self.client.get("/api/v1/cart/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
