"""
Tests for Cart and Wishlist functionality.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.products.tests.factories import (
    InventoryFactory,
    ProductFactory,
    ProductVariantFactory,
)
from apps.stores.tests.factories import StoreFactory, StoreMemberFactory
from apps.users.tests.factories import StoreOwnerFactory, UserFactory

from ..models import Cart, CartItem, Wishlist, WishlistItem
from .factories import CartFactory, CartItemFactory, WishlistFactory, WishlistItemFactory

User = get_user_model()


class CartTest(TestCase):
    """Tests for shopping cart operations."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="cart-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)

        self.product = ProductFactory(store=self.store, slug="cart-product", price=Decimal("49.99"))
        self.variant = ProductVariantFactory(
            product=self.product,
            sku="CART-VAR-001",
            price=Decimal("49.99"),
        )
        InventoryFactory(variant=self.variant, quantity=100)

        self.product2 = ProductFactory(store=self.store, slug="cart-product-2", price=Decimal("29.99"))
        self.variant2 = ProductVariantFactory(
            product=self.product2,
            sku="CART-VAR-002",
            price=Decimal("29.99"),
        )
        InventoryFactory(variant=self.variant2, quantity=50)

    def test_empty_cart(self):
        """Test getting an empty cart."""
        response = self.client.get("/api/v1/cart/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 0)
        self.assertEqual(response.data["total"], 0.0)

    def test_add_item_to_cart(self):
        """Test adding an item to the cart."""
        data = {"variant_id": str(self.variant.id), "quantity": 2}
        response = self.client.post("/api/v1/cart/add/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 1)
        self.assertEqual(response.data["items"][0]["quantity"], 2)

    def test_add_same_item_increments_quantity(self):
        """Test adding the same item twice increments quantity."""
        data = {"variant_id": str(self.variant.id), "quantity": 2}
        self.client.post("/api/v1/cart/add/", data, format="json")
        self.client.post("/api/v1/cart/add/", data, format="json")

        response = self.client.get("/api/v1/cart/")
        self.assertEqual(response.data["items"][0]["quantity"], 4)

    def test_add_multiple_different_items(self):
        """Test adding different items to cart."""
        self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            format="json",
        )
        self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant2.id), "quantity": 2},
            format="json",
        )

        response = self.client.get("/api/v1/cart/")
        self.assertEqual(response.data["item_count"], 2)

    def test_cart_total_calculation(self):
        """Test that cart totals are calculated correctly."""
        self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant.id), "quantity": 2},
            format="json",
        )
        self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant2.id), "quantity": 1},
            format="json",
        )

        response = self.client.get("/api/v1/cart/")
        expected_subtotal = (49.99 * 2) + (29.99 * 1)
        self.assertAlmostEqual(response.data["subtotal"], expected_subtotal, places=2)
        self.assertAlmostEqual(response.data["total"], expected_subtotal, places=2)

    def test_update_cart_item_quantity(self):
        """Test updating cart item quantity."""
        # Add item first
        add_response = self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            format="json",
        )
        item_id = add_response.data["items"][0]["id"]

        # Update quantity
        response = self.client.post(
            "/api/v1/cart/update/",
            {"item_id": item_id, "quantity": 5},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["items"][0]["quantity"], 5)

    def test_remove_cart_item(self):
        """Test removing an item from cart."""
        add_response = self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            format="json",
        )
        item_id = add_response.data["items"][0]["id"]

        response = self.client.post(
            "/api/v1/cart/remove/",
            {"item_id": item_id},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 0)

    def test_clear_cart(self):
        """Test clearing the entire cart."""
        self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            format="json",
        )
        response = self.client.delete("/api/v1/cart/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        cart_response = self.client.get("/api/v1/cart/")
        self.assertEqual(cart_response.data["item_count"], 0)

    def test_add_out_of_stock_item(self):
        """Test adding an out-of-stock item fails."""
        InventoryFactory(variant=self.variant2, quantity=0)
        response = self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant2.id), "quantity": 1},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_add_inactive_variant(self):
        """Test adding an inactive variant fails."""
        self.variant.is_active = False
        self.variant.save()
        response = self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_price_snapshot(self):
        """Test that price snapshot is captured at time of add."""
        response = self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            format="json",
        )
        self.assertEqual(response.data["items"][0]["price_snapshot"], "49.99")

        # Change the variant price
        self.variant.price = Decimal("59.99")
        self.variant.save()

        # Cart should still show old snapshot price
        response = self.client.get("/api/v1/cart/")
        self.assertEqual(response.data["items"][0]["price_snapshot"], "49.99")
        self.assertTrue(response.data["items"][0]["price_changed"])

    def test_cart_summary(self):
        """Test lightweight cart summary endpoint."""
        self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant.id), "quantity": 2},
            format="json",
        )
        response = self.client.get("/api/v1/cart/summary/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 1)

    def test_cart_tenant_isolation(self):
        """Test that users can only see their own cart."""
        other_user = UserFactory(email="other@example.com", password="pass1234")
        StoreMemberFactory(store=self.store, user=other_user, role="customer")

        # User adds item
        self.client.post(
            "/api/v1/cart/add/",
            {"variant_id": str(self.variant.id), "quantity": 1},
            format="json",
        )

        # Other user should have empty cart
        self.client.force_authenticate(user=other_user)
        response = self.client.get("/api/v1/cart/")
        self.assertEqual(response.data["item_count"], 0)


class WishlistTest(TestCase):
    """Tests for wishlist operations."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="wishlist-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)

        self.product = ProductFactory(store=self.store, slug="wishlist-product")
        self.product2 = ProductFactory(store=self.store, slug="wishlist-product-2")

    def test_empty_wishlist(self):
        """Test getting an empty wishlist."""
        response = self.client.get("/api/v1/wishlist/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 0)

    def test_add_to_wishlist(self):
        """Test adding a product to the wishlist."""
        data = {"product_id": str(self.product.id)}
        response = self.client.post("/api/v1/wishlist/add/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["item_count"], 1)

    def test_add_to_wishlist_with_note(self):
        """Test adding a product with a note."""
        data = {"product_id": str(self.product.id), "note": "Birthday gift idea"}
        response = self.client.post("/api/v1/wishlist/add/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["items"][0]["note"], "Birthday gift idea")

    def test_add_same_product_twice(self):
        """Test adding the same product twice doesn't duplicate."""
        data = {"product_id": str(self.product.id)}
        self.client.post("/api/v1/wishlist/add/", data, format="json")
        response = self.client.post("/api/v1/wishlist/add/", data, format="json")
        self.assertEqual(response.data["item_count"], 1)  # Still 1 item

    def test_remove_from_wishlist(self):
        """Test removing a product from the wishlist."""
        self.client.post(
            "/api/v1/wishlist/add/",
            {"product_id": str(self.product.id)},
            format="json",
        )
        response = self.client.post(
            "/api/v1/wishlist/remove/",
            {"product_id": str(self.product.id)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 0)

    def test_clear_wishlist(self):
        """Test clearing the entire wishlist."""
        self.client.post(
            "/api/v1/wishlist/add/",
            {"product_id": str(self.product.id)},
            format="json",
        )
        self.client.post(
            "/api/v1/wishlist/add/",
            {"product_id": str(self.product2.id)},
            format="json",
        )
        response = self.client.delete("/api/v1/wishlist/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        wl_response = self.client.get("/api/v1/wishlist/")
        self.assertEqual(wl_response.data["item_count"], 0)

    def test_add_nonexistent_product(self):
        """Test adding a nonexistent product fails."""
        import uuid
        response = self.client.post(
            "/api/v1/wishlist/add/",
            {"product_id": str(uuid.uuid4())},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_wishlist_tenant_isolation(self):
        """Test that users can only see their own wishlist."""
        other_user = UserFactory(email="other@example.com", password="pass1234")
        StoreMemberFactory(store=self.store, user=other_user, role="customer")

        # Owner adds item
        self.client.post(
            "/api/v1/wishlist/add/",
            {"product_id": str(self.product.id)},
            format="json",
        )

        # Other user should have empty wishlist
        self.client.force_authenticate(user=other_user)
        response = self.client.get("/api/v1/wishlist/")
        self.assertEqual(response.data["item_count"], 0)

    def test_wishlist_summary(self):
        """Test lightweight wishlist summary endpoint."""
        self.client.post(
            "/api/v1/wishlist/add/",
            {"product_id": str(self.product.id)},
            format="json",
        )
        response = self.client.get("/api/v1/wishlist/summary/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["item_count"], 1)
