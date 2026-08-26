"""
Tests for Order creation, payment, coupon validation, and status management.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.cart.tests.factories import CartFactory, CartItemFactory
from apps.products.tests.factories import InventoryFactory, ProductFactory, ProductVariantFactory
from apps.stores.tests.factories import StoreFactory, StoreMemberFactory
from apps.users.tests.factories import StoreOwnerFactory, UserFactory

from ..models import Coupon, Order
from .factories import CouponFactory, OrderFactory, PaymentFactory

User = get_user_model()


class CheckoutTest(TestCase):
    """Tests for the checkout flow (cart → order)."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="checkout-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        self.product = ProductFactory(store=self.store, slug="checkout-prod", price=Decimal("50.00"))
        self.variant = ProductVariantFactory(
            product=self.product,
            sku="CHK-VAR-001",
            price=Decimal("50.00"),
        )
        self.inventory = InventoryFactory(variant=self.variant, quantity=100)

        # Add item to cart
        self.cart = CartFactory(store=self.store, user=self.owner)
        self.cart_item = CartItemFactory(
            cart=self.cart,
            variant=self.variant,
            quantity=2,
            price_snapshot=Decimal("50.00"),
        )

        self.shipping = {
            "line1": "123 Main St",
            "city": "Springfield",
            "state": "IL",
            "postal_code": "62701",
            "country": "US",
        }

    def test_checkout_creates_order(self):
        """Test successful checkout creates an order."""
        data = {"shipping_address": self.shipping}
        self.client.post("/api/v1/orders/checkout/", data, format="json")
        self.assertEqual(Order.objects.count(), 1)

    def test_checkout_calculates_totals(self):
        """Test that checkout calculates correct totals."""
        data = {"shipping_address": self.shipping}
        self.client.post("/api/v1/orders/checkout/", data, format="json")
        order = Order.objects.first()
        self.assertEqual(order.subtotal, Decimal("100.00"))
        self.assertEqual(order.tax, Decimal("8.00"))
        self.assertEqual(order.total, Decimal("108.00"))

    def test_checkout_clears_cart(self):
        """Test that checkout clears the cart."""
        data = {"shipping_address": self.shipping}
        self.client.post("/api/v1/orders/checkout/", data, format="json")
        self.assertEqual(self.cart.cart_items.count(), 0)

    def test_checkout_reserves_stock(self):
        """Test that checkout reserves stock."""
        data = {"shipping_address": self.shipping}
        self.client.post("/api/v1/orders/checkout/", data, format="json")
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved, 2)

    def test_checkout_empty_cart_fails(self):
        """Test checkout with empty cart fails."""
        self.cart.clear()
        data = {"shipping_address": self.shipping}
        response = self.client.post("/api/v1/orders/checkout/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_checkout_insufficient_stock_fails(self):
        """Test checkout with insufficient stock fails."""
        self.inventory.quantity = 1
        self.inventory.save()
        data = {"shipping_address": self.shipping}
        response = self.client.post("/api/v1/orders/checkout/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_checkout_with_coupon(self):
        """Test checkout with a valid coupon."""
        CouponFactory(
            store=self.store,
            code="SAVE10",
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=Decimal("10"),
        )
        data = {"shipping_address": self.shipping, "coupon_code": "SAVE10"}
        response = self.client.post("/api/v1/orders/checkout/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        order = Order.objects.first()
        self.assertEqual(order.discount, Decimal("10.00"))

    def test_checkout_with_invalid_coupon(self):
        """Test checkout with an invalid coupon fails."""
        data = {"shipping_address": self.shipping, "coupon_code": "FAKECODE"}
        response = self.client.post("/api/v1/orders/checkout/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_checkout_creates_order_items(self):
        """Test that order items are created from cart items."""
        data = {"shipping_address": self.shipping}
        self.client.post("/api/v1/orders/checkout/", data, format="json")
        order = Order.objects.first()
        self.assertEqual(order.items.count(), 1)
        item = order.items.first()
        self.assertEqual(item.price, Decimal("50.00"))
        self.assertEqual(item.quantity, 2)


class OrderManagementTest(TestCase):
    """Tests for order status management."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="order-mgmt-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        self.order = OrderFactory(store=self.store, user=self.owner)

    def test_list_orders(self):
        """Test listing orders."""
        response = self.client.get("/api/v1/orders/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_order_detail(self):
        """Test order detail view."""
        response = self.client.get(f"/api/v1/orders/{self.order.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["order_number"], self.order.order_number)

    def test_cancel_order(self):
        """Test cancelling a pending order."""
        response = self.client.post(
            f"/api/v1/orders/{self.order.id}/cancel/",
            {"reason": "Changed my mind"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.CANCELLED)

    def test_update_order_status(self):
        """Test staff updating order status."""
        self.order.status = Order.Status.CONFIRMED
        self.order.save()
        response = self.client.patch(
            f"/api/v1/orders/{self.order.id}/status/",
            {"status": "processing"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PROCESSING)

    def test_invalid_status_transition(self):
        """Test that invalid status transitions are rejected."""
        response = self.client.patch(
            f"/api/v1/orders/{self.order.id}/status/",
            {"status": "shipped"},  # Can't ship a pending order
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_customer_only_sees_own_orders(self):
        """Test that customers only see their own orders."""
        other_user = UserFactory(email="other@example.com", password="pass1234")
        StoreMemberFactory(store=self.store, user=other_user, role="viewer")
        OrderFactory(store=self.store, user=other_user, order_number="ORD-OTHER-001")

        self.client.force_authenticate(user=other_user)
        response = self.client.get("/api/v1/orders/")
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["order_number"], "ORD-OTHER-001")


class CouponTest(TestCase):
    """Tests for coupon CRUD and validation."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="coupon-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        self.coupon = CouponFactory(
            store=self.store,
            code="TEST10",
            discount_type=Coupon.DiscountType.PERCENTAGE,
            discount_value=Decimal("10"),
        )

    def test_list_coupons(self):
        response = self.client.get("/api/v1/orders/coupons/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_create_coupon(self):
        data = {
            "code": "SUMMER20",
            "discount_type": "percentage",
            "discount_value": "20",
            "valid_from": "2024-01-01T00:00:00Z",
            "valid_until": "2024-12-31T23:59:59Z",
        }
        response = self.client.post("/api/v1/orders/coupons/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_validate_coupon(self):
        data = {"coupon_code": "TEST10", "subtotal": "100.00"}
        response = self.client.post("/api/v1/orders/coupons/validate/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertEqual(response.data["data"]["discount_amount"], 10.0)

    def test_validate_expired_coupon(self):
        from datetime import timedelta

        from django.utils import timezone

        self.coupon.valid_until = timezone.now() - timedelta(days=1)
        self.coupon.save()
        data = {"coupon_code": "TEST10", "subtotal": "100.00"}
        response = self.client.post("/api/v1/orders/coupons/validate/", data, format="json")
        self.assertFalse(response.data["success"])

    def test_validate_nonexistent_coupon(self):
        data = {"coupon_code": "DOESNOTEXIST", "subtotal": "100.00"}
        response = self.client.post("/api/v1/orders/coupons/validate/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class PaymentTest(TestCase):
    """Tests for payment initialization."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="payment-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        self.order = OrderFactory(store=self.store, user=self.owner, total=Decimal("108.00"))
        PaymentFactory(store=self.store, order=self.order, amount=Decimal("108.00"))

    def test_get_payment_status(self):
        """Test checking payment status."""
        response = self.client.get(f"/api/v1/orders/{self.order.id}/payment-status/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)

    def test_order_list_shows_payments(self):
        """Test that order list includes payment info."""
        response = self.client.get(f"/api/v1/orders/{self.order.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("payments", response.data)
