"""
Tests for the product catalog: categories, brands, products, variants, inventory.
"""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.stores.tests.factories import StoreFactory, StoreMemberFactory
from apps.users.tests.factories import StoreOwnerFactory

from ..models import Product
from .factories import (
    BrandFactory,
    CategoryFactory,
    InventoryFactory,
    ProductFactory,
    ProductVariantFactory,
)

User = get_user_model()


class CategoryTest(TestCase):
    """Tests for category CRUD and tree structure."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="cat-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        self.parent = CategoryFactory(store=self.store, name="Electronics", slug="electronics")
        self.child = CategoryFactory(
            store=self.store, name="Phones", slug="phones", parent=self.parent
        )

    def test_create_category(self):
        data = {"name": "Laptops", "slug": "laptops"}
        response = self.client.post("/api/v1/products/categories/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_list_top_level_categories(self):
        response = self.client.get("/api/v1/products/categories/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Only parent should be in top-level list
        self.assertEqual(len(response.data["results"]), 1)

    def test_category_detail_includes_children(self):
        response = self.client.get(f"/api/v1/products/categories/{self.parent.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["children"]), 1)

    def test_category_tree_endpoint(self):
        response = self.client.get("/api/v1/products/categories/tree/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(len(response.data[0]["children"]), 1)


class BrandTest(TestCase):
    """Tests for brand CRUD."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="brand-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))
        self.brand = BrandFactory(store=self.store, name="Nike", slug="nike")

    def test_create_brand(self):
        data = {"name": "Adidas", "slug": "adidas"}
        response = self.client.post("/api/v1/products/brands/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_list_brands(self):
        response = self.client.get("/api/v1/products/brands/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_brand_detail(self):
        response = self.client.get(f"/api/v1/products/brands/{self.brand.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Nike")


class ProductTest(TestCase):
    """Tests for product CRUD with filtering and search."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="product-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        self.category = CategoryFactory(store=self.store, name="Shoes", slug="shoes")
        self.brand = BrandFactory(store=self.store, name="Nike", slug="nike-np")
        self.product = ProductFactory(
            store=self.store,
            name="Air Max 90",
            slug="air-max-90",
            price=Decimal("129.99"),
            category=self.category,
            brand=self.brand,
            sku="AM90-001",
        )

    def test_create_product(self):
        data = {
            "name": "Air Force 1",
            "price": "99.99",
            "sku": "AF1-001",
            "category": str(self.category.id),
            "brand": str(self.brand.id),
        }
        response = self.client.post("/api/v1/products/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Product.objects.count(), 2)

    def test_create_product_with_variant(self):
        data = {
            "name": "Jordan 1",
            "price": "179.99",
            "sku": "J1-001",
            "variants": [
                {
                    "name": "Red / Size 10",
                    "sku": "J1-001-R10",
                    "price": "179.99",
                    "attributes": {"color": "Red", "size": "10"},
                    "inventory": {"quantity": 50},
                }
            ],
        }
        response = self.client.post("/api/v1/products/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        product = Product.objects.get(slug="jordan-1")
        self.assertEqual(product.variants.count(), 1)
        self.assertEqual(product.variants.first().inventory.quantity, 50)

    def test_list_products(self):
        response = self.client.get("/api/v1/products/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_product_detail(self):
        response = self.client.get(f"/api/v1/products/{self.product.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Air Max 90")

    def test_search_products(self):
        ProductFactory(store=self.store, name="Nike Running Shoes", slug="nike-running", price=Decimal("89.99"), sku="NR-001")
        response = self.client.get("/api/v1/products/?search=Nike")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)  # Only "Nike Running Shoes"

    def test_filter_by_category(self):
        ProductFactory(store=self.store, name="Shirt", slug="shirt", price=Decimal("29.99"), sku="SH-001")
        response = self.client.get(f"/api/v1/products/?category={self.category.id}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)  # Only Air Max 90 (in Shoes category)

    def test_filter_by_price_range(self):
        ProductFactory(store=self.store, name="Cheap Shoe", slug="cheap-shoe", price=Decimal("19.99"), sku="CS-001")
        ProductFactory(store=self.store, name="Expensive Shoe", slug="exp-shoe", price=Decimal("299.99"), sku="ES-001")
        response = self.client.get("/api/v1/products/?min_price=50&max_price=200")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)  # Only Air Max 90 ($129.99)

    def test_sorting(self):
        ProductFactory(store=self.store, name="AAA Product", slug="aaa", price=Decimal("10.00"), sku="AAA-001")
        ProductFactory(store=self.store, name="ZZZ Product", slug="zzz", price=Decimal("50.00"), sku="ZZZ-001")
        response = self.client.get("/api/v1/products/?ordering=name")
        self.assertEqual(response.data["results"][0]["name"], "AAA Product")

    def test_tenant_isolation(self):
        """Products from other stores should not appear."""
        other_owner = StoreOwnerFactory(email="other@example.com", password="pass1234")
        other_store = StoreFactory(owner=other_owner, slug="other-store-p")
        StoreMemberFactory(store=other_store, user=other_owner, role="owner")
        ProductFactory(store=other_store, name="Other Product", slug="other-prod", sku="OTH-001")

        response = self.client.get("/api/v1/products/")
        self.assertEqual(len(response.data["results"]), 1)  # Only own products


class ProductVariantTest(TestCase):
    """Tests for product variants."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="variant-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        self.product = ProductFactory(store=self.store, slug="variant-parent")
        self.variant = ProductVariantFactory(
            product=self.product,
            name="Red / Large",
            sku="VP-RED-L",
            price=Decimal("34.99"),
        )
        InventoryFactory(variant=self.variant, quantity=50)

    def test_list_variants(self):
        response = self.client.get(f"/api/v1/products/{self.product.id}/variants/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)

    def test_add_variant_to_product(self):
        data = {
            "name": "Blue / Medium",
            "sku": "VP-BLU-M",
            "price": "34.99",
            "attributes": {"color": "Blue", "size": "M"},
            "inventory": {"quantity": 30},
        }
        response = self.client.post(
            f"/api/v1/products/{self.product.id}/add_variant/",
            data,
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.product.variants.count(), 2)


class InventoryTest(TestCase):
    """Tests for inventory management."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="inv-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        self.product = ProductFactory(store=self.store, slug="inv-parent")
        self.variant = ProductVariantFactory(product=self.product, sku="INV-VAR-001")
        self.inventory = InventoryFactory(variant=self.variant, quantity=100, reserved=10)

    def test_inventory_detail(self):
        response = self.client.get(
            f"/api/v1/products/variants/{self.variant.id}/inventory/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_adjust_add_stock(self):
        response = self.client.post(
            f"/api/v1/products/variants/{self.variant.id}/inventory/{self.inventory.id}/adjust/",
            {"quantity": 50, "action": "add"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.quantity, 150)

    def test_adjust_deduct_stock(self):
        response = self.client.post(
            f"/api/v1/products/variants/{self.variant.id}/inventory/{self.inventory.id}/adjust/",
            {"quantity": 20, "action": "deduct"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.quantity, 80)

    def test_adjust_insufficient_stock(self):
        response = self.client.post(
            f"/api/v1/products/variants/{self.variant.id}/inventory/{self.inventory.id}/adjust/",
            {"quantity": 200, "action": "deduct"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_reserve_stock(self):
        response = self.client.post(
            f"/api/v1/products/variants/{self.variant.id}/inventory/{self.inventory.id}/adjust/",
            {"quantity": 20, "action": "reserve"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved, 30)

    def test_release_stock(self):
        response = self.client.post(
            f"/api/v1/products/variants/{self.variant.id}/inventory/{self.inventory.id}/adjust/",
            {"quantity": 5, "action": "release"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.reserved, 5)

    def test_restock(self):
        response = self.client.post(
            f"/api/v1/products/variants/{self.variant.id}/inventory/{self.inventory.id}/restock/",
            {"quantity": 200},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.inventory.refresh_from_db()
        self.assertEqual(self.inventory.quantity, 300)
