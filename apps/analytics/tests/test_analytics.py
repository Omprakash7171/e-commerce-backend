"""
Tests for Analytics Dashboard.
"""
from decimal import Decimal
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient

from apps.orders.tests.factories import OrderFactory, OrderItemFactory, PaymentFactory
from apps.orders.models import Order, Payment
from apps.products.tests.factories import ProductFactory
from apps.reviews.tests.factories import ReviewFactory
from apps.stores.tests.factories import StoreFactory, StoreMemberFactory
from apps.users.tests.factories import StoreOwnerFactory

User = get_user_model()


class StoreAnalyticsTest(TestCase):
    """Tests for the store analytics dashboard."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="analytics-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        # Create test data
        self.product = ProductFactory(store=self.store, slug="analytics-prod")

        # Confirmed order
        self.order = OrderFactory(
            store=self.store,
            user=self.owner,
            status=Order.Status.DELIVERED,
            total=Decimal("150.00"),
        )
        OrderItemFactory(
            order=self.order,
            product_name="Test Product",
            price=Decimal("50.00"),
            quantity=3,
            line_total=Decimal("150.00"),
        )
        PaymentFactory(
            store=self.store,
            order=self.order,
            amount=Decimal("150.00"),
            status=Payment.Status.SUCCEEDED,
        )

        # Pending order
        OrderFactory(
            store=self.store,
            user=self.owner,
            status=Order.Status.PENDING,
            total=Decimal("75.00"),
        )

        # Review
        ReviewFactory(
            store=self.store,
            product=self.product,
            user=self.owner,
            rating=5,
            is_approved=True,
        )

    def test_dashboard_returns_all_sections(self):
        """Test that the dashboard returns all expected sections."""
        response = self.client.get("/api/v1/analytics/dashboard/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        data = response.data["data"]
        self.assertIn("revenue", data)
        self.assertIn("orders", data)
        self.assertIn("customers", data)
        self.assertIn("products", data)
        self.assertIn("reviews", data)
        self.assertIn("revenue_chart", data)
        self.assertIn("top_products", data)

    def test_revenue_stats(self):
        """Test that revenue stats are calculated correctly."""
        response = self.client.get("/api/v1/analytics/dashboard/")
        revenue = response.data["data"]["revenue"]
        self.assertEqual(revenue["total"], 150.0)

    def test_order_stats(self):
        """Test that order stats are calculated correctly."""
        response = self.client.get("/api/v1/analytics/dashboard/")
        orders = response.data["data"]["orders"]
        self.assertEqual(orders["total"], 2)
        self.assertEqual(orders["pending"], 1)
        self.assertEqual(orders["completed"], 1)

    def test_review_stats(self):
        """Test that review stats are calculated correctly."""
        response = self.client.get("/api/v1/analytics/dashboard/")
        reviews = response.data["data"]["reviews"]
        self.assertEqual(reviews["total_reviews"], 1)
        self.assertEqual(reviews["average_rating"], 5.0)

    def test_top_products(self):
        """Test that top products are returned."""
        response = self.client.get("/api/v1/analytics/dashboard/")
        top = response.data["data"]["top_products"]
        self.assertEqual(len(top), 1)
        self.assertEqual(top[0]["product_name"], "Test Product")

    def test_non_staff_cannot_access(self):
        """Test that non-staff users cannot access analytics."""
        from apps.users.tests.factories import UserFactory
        user = UserFactory(email="customer@example.com", password="pass1234")
        StoreMemberFactory(store=self.store, user=user, role="viewer")
        self.client.force_authenticate(user=user)
        response = self.client.get("/api/v1/analytics/dashboard/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


class SalesReportTest(TestCase):
    """Tests for the sales report endpoint."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="sales-report-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        # Create orders in the last 30 days
        for i in range(5):
            OrderFactory(
                store=self.store,
                user=self.owner,
                status=Order.Status.DELIVERED,
                total=Decimal("100.00"),
                created_at=timezone.now() - timedelta(days=i),
            )

    def test_sales_report_default_range(self):
        """Test sales report with default 30-day range."""
        response = self.client.get("/api/v1/analytics/sales-report/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        data = response.data["data"]
        self.assertEqual(data["summary"]["total_orders"], 5)
        self.assertEqual(data["summary"]["total_revenue"], 500.0)

    def test_sales_report_custom_range(self):
        """Test sales report with custom date range."""
        from datetime import date
        today = date.today()
        response = self.client.get(
            f"/api/v1/analytics/sales-report/?date_from={today}&date_to={today}"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_sales_report_includes_daily_breakdown(self):
        """Test that daily breakdown is included."""
        response = self.client.get("/api/v1/analytics/sales-report/")
        daily = response.data["data"]["daily"]
        self.assertGreater(len(daily), 0)


class SearchServiceTest(TestCase):
    """Tests for the search service."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="search-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

        self.product1 = ProductFactory(
            store=self.store,
            name="Blue Running Shoes",
            slug="blue-shoes",
            price=Decimal("89.99"),
            sku="BRSH-001",
            is_active=True,
        )
        self.product2 = ProductFactory(
            store=self.store,
            name="Red Basketball Shoes",
            slug="red-shoes",
            price=Decimal("129.99"),
            sku="RBSH-001",
            is_active=True,
        )
        self.product3 = ProductFactory(
            store=self.store,
            name="Green Hiking Boots",
            slug="green-boots",
            price=Decimal("159.99"),
            sku="GHB-001",
            is_active=True,
        )

    def test_search_by_name(self):
        """Test searching by product name."""
        from apps.common.search_service import SearchService
        result = SearchService.search_products(
            store=self.store,
            query="shoes",
        )
        self.assertEqual(result["pagination"]["total_count"], 2)

    def test_search_by_sku(self):
        """Test searching by SKU."""
        from apps.common.search_service import SearchService
        result = SearchService.search_products(
            store=self.store,
            query="BRSH",
        )
        self.assertEqual(result["pagination"]["total_count"], 1)

    def test_filter_by_price_range(self):
        """Test filtering by price range."""
        from apps.common.search_service import SearchService
        result = SearchService.search_products(
            store=self.store,
            min_price=100,
            max_price=200,
        )
        self.assertEqual(result["pagination"]["total_count"], 2)

    def test_sorting_by_price(self):
        """Test sorting by price."""
        from apps.common.search_service import SearchService
        result = SearchService.search_products(
            store=self.store,
            ordering="price",
        )
        prices = [r["price"] for r in result["results"]]
        self.assertEqual(prices, sorted(prices))

    def test_pagination(self):
        """Test pagination."""
        from apps.common.search_service import SearchService
        result = SearchService.search_products(
            store=self.store,
            page=1,
            page_size=2,
        )
        self.assertEqual(len(result["results"]), 2)
        self.assertEqual(result["pagination"]["total_count"], 3)
        self.assertTrue(result["pagination"]["has_next"])

    def test_facets_computed(self):
        """Test that facets are computed."""
        from apps.common.search_service import SearchService
        result = SearchService.search_products(store=self.store)
        self.assertIn("facets", result)
        self.assertIn("price_range", result["facets"])

    def test_search_suggestions(self):
        """Test search suggestions."""
        from apps.common.search_service import SearchService
        suggestions = SearchService.get_suggestions(self.store, "sho")
        self.assertGreater(len(suggestions), 0)

    def test_tenant_isolation(self):
        """Test that search results are tenant-scoped."""
        from apps.common.search_service import SearchService
        other_owner = StoreOwnerFactory(email="other@example.com", password="pass1234")
        other_store = StoreFactory(owner=other_owner, slug="other-search-store")
        ProductFactory(store=other_store, name="Blue Running Shoes", slug="other-shoes", sku="OTH-001")

        result = SearchService.search_products(store=self.store, query="shoes")
        self.assertEqual(result["pagination"]["total_count"], 2)  # Only our store's products


class CacheServiceTest(TestCase):
    """Tests for the cache service."""

    def setUp(self):
        from apps.common.cache_service import CacheService
        self.cache = CacheService

    def test_set_and_get(self):
        """Test basic set and get."""
        self.cache.set("test_key", {"data": "test"}, ttl=60)
        result = self.cache.get("test_key")
        self.assertEqual(result, {"data": "test"})

    def test_get_miss(self):
        """Test cache miss returns None."""
        result = self.cache.get("nonexistent_key")
        self.assertIsNone(result)

    def test_invalidate(self):
        """Test cache invalidation."""
        self.cache.set("test_key", "value", ttl=60)
        self.cache.invalidate("test_key")
        result = self.cache.get("test_key")
        self.assertIsNone(result)

    def test_get_or_set(self):
        """Test get_or_set with callback."""
        call_count = 0

        def compute():
            nonlocal call_count
            call_count += 1
            return "computed_value"

        # First call — should compute
        result = self.cache.get_or_set("test_gos", compute, ttl=60)
        self.assertEqual(result, "computed_value")
        self.assertEqual(call_count, 1)

        # Second call — should use cache
        result = self.cache.get_or_set("test_gos", compute, ttl=60)
        self.assertEqual(result, "computed_value")
        self.assertEqual(call_count, 1)  # Not called again
