"""
Analytics views for store dashboard.

All queries use Django ORM aggregation for performance.
Results are cached in Redis with configurable TTL.
"""
import logging
from datetime import timedelta

from django.db.models import Avg, Count, F, Q, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.orders.models import Order, Payment
from apps.products.models import Product, ProductVariant
from apps.reviews.models import Review
from apps.stores.permissions import IsStoreManagerOrAbove
from apps.stores.models import StoreMember

logger = logging.getLogger("apps.analytics")


class StoreAnalyticsView(APIView):
    """
    Comprehensive store analytics dashboard.

    Returns:
    - Revenue stats (total, this month, last month, growth %)
    - Order stats (total, pending, completed, cancelled)
    - Customer stats (total, new this month, returning)
    - Product stats (total, active, low stock)
    - Revenue chart data (last 12 months)
    - Top selling products
    - Recent orders
    """
    permission_classes = [IsStoreManagerOrAbove]

    def get(self, request, store_pk=None):
        store = request.store
        now = timezone.now()
        this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_month_start = (this_month_start - timedelta(days=1)).replace(day=1)
        thirty_days_ago = now - timedelta(days=30)
        ninety_days_ago = now - timedelta(days=90)

        # === Revenue Stats ===
        confirmed_statuses = [
            Order.Status.CONFIRMED,
            Order.Status.PROCESSING,
            Order.Status.SHIPPED,
            Order.Status.DELIVERED,
        ]

        total_revenue = Order.objects.filter(
            store=store, status__in=confirmed_statuses
        ).aggregate(total=Sum("total"))["total"] or 0

        this_month_revenue = Order.objects.filter(
            store=store,
            status__in=confirmed_statuses,
            created_at__gte=this_month_start,
        ).aggregate(total=Sum("total"))["total"] or 0

        last_month_revenue = Order.objects.filter(
            store=store,
            status__in=confirmed_statuses,
            created_at__gte=last_month_start,
            created_at__lt=this_month_start,
        ).aggregate(total=Sum("total"))["total"] or 0

        revenue_growth = 0
        if last_month_revenue > 0:
            revenue_growth = round(
                ((this_month_revenue - last_month_revenue) / last_month_revenue) * 100, 1
            )

        # === Order Stats ===
        total_orders = Order.objects.filter(store=store).count()
        orders_this_month = Order.objects.filter(
            store=store, created_at__gte=this_month_start
        ).count()
        pending_orders = Order.objects.filter(
            store=store, status=Order.Status.PENDING
        ).count()
        completed_orders = Order.objects.filter(
            store=store, status__in=confirmed_statuses
        ).count()
        cancelled_orders = Order.objects.filter(
            store=store, status=Order.Status.CANCELLED
        ).count()

        # === Customer Stats ===
        from django.contrib.auth import get_user_model
        User = get_user_model()

        total_customers = Order.objects.filter(
            store=store
        ).values("user").distinct().count()

        new_customers_this_month = Order.objects.filter(
            store=store,
            created_at__gte=this_month_start,
        ).values("user").distinct().count()

        # Returning customers (ordered more than once in last 90 days)
        customers_with_multiple_orders = (
            Order.objects.filter(
                store=store,
                created_at__gte=ninety_days_ago,
                status__in=confirmed_statuses,
            )
            .values("user")
            .annotate(order_count=Count("id"))
            .filter(order_count__gt=1)
            .count()
        )

        # === Product Stats ===
        total_products = Product.objects.filter(store=store).count()
        active_products = Product.objects.filter(store=store, is_active=True).count()
        total_variants = ProductVariant.objects.filter(
            product__store=store
        ).count()

        # Low stock variants
        low_stock_count = 0
        from apps.products.models import Inventory
        low_stock_variants = Inventory.objects.filter(
            variant__product__store=store,
            quantity__lte=F("low_stock_threshold"),
            quantity__gt=0,
        ).count()
        out_of_stock = Inventory.objects.filter(
            variant__product__store=store,
            quantity=0,
            allow_backorder=False,
        ).count()

        # === Revenue Chart (last 12 months) ===
        twelve_months_ago = now - timedelta(days=365)
        monthly_revenue = (
            Order.objects.filter(
                store=store,
                status__in=confirmed_statuses,
                created_at__gte=twelve_months_ago,
            )
            .annotate(month=TruncMonth("created_at"))
            .values("month")
            .annotate(revenue=Sum("total"), order_count=Count("id"))
            .order_by("month")
        )

        revenue_chart = [
            {
                "month": item["month"].strftime("%Y-%m"),
                "revenue": float(item["revenue"]),
                "orders": item["order_count"],
            }
            for item in monthly_revenue
        ]

        # === Top Selling Products ===
        from apps.orders.models import OrderItem

        top_products = (
            OrderItem.objects.filter(
                order__store=store,
                order__status__in=confirmed_statuses,
            )
            .values("product_name", "sku")
            .annotate(
                total_sold=Sum("quantity"),
                total_revenue=Sum("line_total"),
            )
            .order_by("-total_sold")[:10]
        )

        # === Average Order Value ===
        avg_order_value = Order.objects.filter(
            store=store,
            status__in=confirmed_statuses,
        ).aggregate(avg=Avg("total"))["avg"] or 0

        # === Review Stats ===
        review_stats = Review.objects.filter(
            store=store, is_approved=True
        ).aggregate(
            avg_rating=Avg("rating"),
            total_reviews=Count("id"),
        )

        return Response({
            "success": True,
            "data": {
                "revenue": {
                    "total": float(total_revenue),
                    "this_month": float(this_month_revenue),
                    "last_month": float(last_month_revenue),
                    "growth_percent": revenue_growth,
                },
                "orders": {
                    "total": total_orders,
                    "this_month": orders_this_month,
                    "pending": pending_orders,
                    "completed": completed_orders,
                    "cancelled": cancelled_orders,
                    "avg_order_value": round(float(avg_order_value), 2),
                },
                "customers": {
                    "total": total_customers,
                    "new_this_month": new_customers_this_month,
                    "returning_90d": customers_with_multiple_orders,
                },
                "products": {
                    "total": total_products,
                    "active": active_products,
                    "variants": total_variants,
                    "low_stock": low_stock_count,
                    "out_of_stock": out_of_stock,
                },
                "reviews": {
                    "average_rating": round(review_stats["avg_rating"] or 0, 1),
                    "total_reviews": review_stats["total_reviews"],
                },
                "revenue_chart": revenue_chart,
                "top_products": list(top_products),
            },
        })


class SalesReportView(APIView):
    """
    Detailed sales report with date range filtering.
    """
    permission_classes = [IsStoreManagerOrAbove]

    def get(self, request, store_pk=None):
        store = request.store
        now = timezone.now()

        # Parse date range
        date_from = request.query_params.get("date_from")
        date_to = request.query_params.get("date_to")

        if date_from:
            from django.utils.dateparse import parse_date
            date_from = parse_date(date_from)
        else:
            date_from = (now - timedelta(days=30)).date()

        if date_to:
            from django.utils.dateparse import parse_date
            date_to = parse_date(date_to)
        else:
            date_to = now.date()

        confirmed_statuses = [
            Order.Status.CONFIRMED,
            Order.Status.PROCESSING,
            Order.Status.SHIPPED,
            Order.Status.DELIVERED,
        ]

        orders = Order.objects.filter(
            store=store,
            status__in=confirmed_statuses,
            created_at__date__gte=date_from,
            created_at__date__lte=date_to,
        )

        # Daily breakdown
        daily_data = (
            orders
            .annotate(date=TruncDate("created_at"))
            .values("date")
            .annotate(
                revenue=Sum("total"),
                order_count=Count("id"),
                avg_order_value=Avg("total"),
            )
            .order_by("date")
        )

        daily = [
            {
                "date": item["date"].isoformat(),
                "revenue": float(item["revenue"]),
                "orders": item["order_count"],
                "avg_order_value": round(float(item["avg_order_value"]), 2),
            }
            for item in daily_data
        ]

        # Summary
        summary = orders.aggregate(
            total_revenue=Sum("total"),
            total_orders=Count("id"),
            avg_order_value=Avg("total"),
        )

        # Payment method breakdown
        payment_breakdown = (
            Payment.objects.filter(
                order__store=store,
                order__status__in=confirmed_statuses,
                status=Payment.Status.SUCCEEDED,
                created_at__date__gte=date_from,
                created_at__date__lte=date_to,
            )
            .values("method")
            .annotate(count=Count("id"), total=Sum("amount"))
        )

        return Response({
            "success": True,
            "data": {
                "date_from": date_from.isoformat(),
                "date_to": date_to.isoformat(),
                "summary": {
                    "total_revenue": float(summary["total_revenue"] or 0),
                    "total_orders": summary["total_orders"],
                    "avg_order_value": round(float(summary["avg_order_value"] or 0), 2),
                },
                "daily": daily,
                "payment_methods": list(payment_breakdown),
            },
        })


class ProductAnalyticsView(APIView):
    """
    Product performance analytics.
    """
    permission_classes = [IsStoreManagerOrAbove]

    def get(self, request, store_pk=None):
        from apps.orders.models import OrderItem

        store = request.store
        confirmed_statuses = [
            Order.Status.CONFIRMED,
            Order.Status.PROCESSING,
            Order.Status.SHIPPED,
            Order.Status.DELIVERED,
        ]

        # Top products by revenue
        top_by_revenue = (
            OrderItem.objects.filter(
                order__store=store,
                order__status__in=confirmed_statuses,
            )
            .values("product_name", "sku")
            .annotate(
                total_sold=Sum("quantity"),
                total_revenue=Sum("line_total"),
                avg_price=Avg("price"),
            )
            .order_by("-total_revenue")[:20]
        )

        # Products by rating
        from django.db.models import Avg as DjangoAvg
        products_by_rating = (
            Review.objects.filter(
                store=store,
                is_approved=True,
            )
            .values("product__name")
            .annotate(
                avg_rating=DjangoAvg("rating"),
                review_count=Count("id"),
            )
            .filter(review_count__gte=3)
            .order_by("-avg_rating")[:10]
        )

        return Response({
            "success": True,
            "data": {
                "top_by_revenue": list(top_by_revenue),
                "top_by_rating": list(products_by_rating),
            },
        })
