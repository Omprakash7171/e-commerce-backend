"""
Views for Orders, Payments, and Coupons.

Key flows:
- Checkout: POST /api/v1/orders/checkout/ → creates order from cart
- Payment: POST /api/v1/orders/{id}/create-payment/ → Stripe PaymentIntent
- Webhook: POST /api/v1/orders/webhook/ → Stripe event handler
- Status: PATCH /api/v1/orders/{id}/status/ → staff updates
"""
import json
import logging

from django.conf import settings
from django.db.models import Count, Q
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.utils.decorators import method_decorator
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.stores.base import TenantViewSet
from apps.stores.permissions import IsStoreManagerOrAbove, IsStoreStaffOrAbove

from .tasks import send_order_confirmation_email
from .models import Coupon, CouponUsage, Order, OrderItem, Payment
from .serializers import (
    CancelOrderSerializer,
    CheckoutSerializer,
    CouponCreateSerializer,
    CouponDetailSerializer,
    CouponListSerializer,
    OrderDetailSerializer,
    OrderListSerializer,
    OrderStatusUpdateSerializer,
    PaymentSerializer,
    ValidateCouponSerializer,
)
from .services.order_service import (
    CartEmptyError,
    CouponError,
    InsufficientStockError,
    OrderCancellationError,
    OrderService,
    OrderStatusError,
)
from .services.payment import PaymentError, PaymentService

logger = logging.getLogger("apps.orders")


# =============================================================================
# Order ViewSet
# =============================================================================
class OrderViewSet(TenantViewSet):
    """
    Order management.

    - POST /orders/checkout/       → Create order from cart
    - GET  /orders/                → List orders (filtered by role)
    - GET  /orders/{id}/           → Order detail
    - POST /orders/{id}/create-payment/ → Initialize Stripe payment
    - POST /orders/{id}/cancel/    → Cancel order
    - PATCH /orders/{id}/status/   → Update status (staff only)
    """

    def get_serializer_class(self):
        if self.action == "list":
            return OrderListSerializer
        return OrderDetailSerializer

    def get_permissions(self):
        if self.action == "checkout":
            return [permissions.IsAuthenticated()]
        if self.action in ("status",):
            return [IsStoreStaffOrAbove()]
        if self.action in ("cancel",):
            return [permissions.IsAuthenticated()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        qs = Order.objects.filter(store=self.request.store).select_related(
            "user", "coupon"
        ).prefetch_related("items", "payments")

        # Customers see only their own orders
        if not user.is_staff and not user.is_admin_role:
            qs = qs.filter(user=user)

        # Filter by status
        order_status = self.request.query_params.get("status")
        if order_status:
            qs = qs.filter(status=order_status)

        # Search by order number
        search = self.request.query_params.get("search")
        if search:
            qs = qs.filter(order_number__icontains=search)

        # Date range
        date_from = self.request.query_params.get("date_from")
        date_to = self.request.query_params.get("date_to")
        if date_from:
            qs = qs.filter(created_at__date__gte=date_from)
        if date_to:
            qs = qs.filter(created_at__date__lte=date_to)

        return qs

    @action(detail=False, methods=["post"], url_path="checkout")
    def checkout(self, request):
        """Create an order from the user's cart."""
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            order = OrderService.create_order_from_cart(
                user=request.user,
                store=request.store,
                shipping_address=serializer.validated_data["shipping_address"],
                billing_address=serializer.validated_data.get("billing_address"),
                coupon_code=serializer.validated_data.get("coupon_code", ""),
                customer_notes=serializer.validated_data.get("customer_notes", ""),
            )

            # Send confirmation email asynchronously
            send_order_confirmation_email.delay(str(order.id))

            return Response(
                OrderDetailSerializer(order).data,
                status=status.HTTP_201_CREATED,
            )

        except CartEmptyError as e:
            return Response(
                {"success": False, "error": {"code": "empty_cart", "message": str(e)}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except InsufficientStockError as e:
            return Response(
                {"success": False, "error": {"code": "insufficient_stock", "message": str(e)}},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except CouponError as e:
            return Response(
                {"success": False, "error": {"code": "invalid_coupon", "message": str(e)}},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=["post"], url_path="create-payment")
    def create_payment(self, request, pk=None):
        """Initialize a Stripe PaymentIntent for an order."""
        order = self.get_object()

        if order.status != Order.Status.PENDING:
            return Response(
                {"success": False, "error": {"code": "invalid_status", "message": "Order is not pending."}},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            payment_data = PaymentService.create_payment_intent(
                order=order,
                amount=order.total,
                currency=order.currency.lower(),
            )

            # Update the payment record
            payment = order.payments.filter(status="pending").first()
            if payment:
                payment.stripe_payment_id = payment_data["payment_intent_id"]
                payment.stripe_client_secret = payment_data["client_secret"]
                payment.save(update_fields=["stripe_payment_id", "stripe_client_secret", "updated_at"])

            return Response({
                "success": True,
                "data": payment_data,
            })

        except PaymentError as e:
            return Response(
                {"success": False, "error": {"code": "payment_error", "message": str(e)}},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        """Cancel an order (customer or staff)."""
        order = self.get_object()
        serializer = CancelOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            OrderService.cancel_order(
                order,
                reason=serializer.validated_data.get("reason", ""),
            )
            return Response(
                {"success": True, "message": "Order cancelled successfully."},
            )
        except OrderCancellationError as e:
            return Response(
                {"success": False, "error": {"code": "cannot_cancel", "message": str(e)}},
                status=status.HTTP_400_BAD_REQUEST,
            )

    @action(detail=True, methods=["patch"], url_path="status")
    def update_status(self, request, pk=None):
        """Update order status (staff only)."""
        order = self.get_object()
        serializer = OrderStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data["status"]

        # Validate status transitions
        valid_transitions = {
            Order.Status.CONFIRMED: [Order.Status.PROCESSING, Order.Status.CANCELLED],
            Order.Status.PROCESSING: [Order.Status.SHIPPED, Order.Status.CANCELLED],
            Order.Status.SHIPPED: [Order.Status.DELIVERED],
        }

        allowed = valid_transitions.get(order.status, [])
        if new_status not in allowed:
            return Response(
                {
                    "success": False,
                    "error": {
                        "code": "invalid_transition",
                        "message": f"Cannot transition from '{order.status}' to '{new_status}'.",
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        from django.utils import timezone

        order.status = new_status
        if new_status == Order.Status.SHIPPED:
            order.shipped_at = timezone.now()
        elif new_status == Order.Status.DELIVERED:
            order.delivered_at = timezone.now()

        internal_notes = serializer.validated_data.get("internal_notes")
        if internal_notes:
            order.internal_notes = internal_notes

        order.save()

        return Response(OrderDetailSerializer(order).data)

    @action(detail=True, methods=["get"], url_path="payment-status")
    def payment_status(self, request, pk=None):
        """Check the payment status of an order."""
        order = self.get_object()
        payments = order.payments.all()
        return Response(PaymentSerializer(payments, many=True).data)


# =============================================================================
# Stripe Webhook Handler
# =============================================================================
@method_decorator(csrf_exempt, name="dispatch")
class StripeWebhookView(APIView):
    """
    Handle Stripe webhook events.

    Events handled:
    - payment_intent.succeeded → Confirm order, deduct stock
    - payment_intent.payment_failed → Log failure
    - charge.refunded → Update refund status
    """
    permission_classes = []  # No auth — Stripe sends these

    def post(self, request):
        payload = request.body
        sig_header = request.META.get("HTTP_STRIPE_SIGNATURE", "")

        try:
            event = PaymentService.verify_webhook_signature(payload, sig_header)
        except PaymentError as e:
            return HttpResponse(str(e), status=400)

        event_type = event["type"]

        if event_type == "payment_intent.succeeded":
            self._handle_payment_success(event["data"]["object"])
        elif event_type == "payment_intent.payment_failed":
            self._handle_payment_failure(event["data"]["object"])
        elif event_type == "charge.refunded":
            self._handle_refund(event["data"]["object"])
        else:
            logger.info("Unhandled webhook event: %s", event_type)

        return HttpResponse(status=200)

    def _handle_payment_success(self, payment_intent: dict) -> None:
        pi_id = payment_intent["id"]
        logger.info("Payment succeeded: %s", pi_id)

        try:
            payment = Payment.objects.get(stripe_payment_id=pi_id)
            payment.status = Payment.Status.SUCCEEDED
            payment.metadata = payment_intent
            payment.save(update_fields=["status", "metadata", "updated_at"])

            order = payment.order
            OrderService.confirm_order(order)

        except Exception as e:
            logger.error("Error processing payment success: %s", str(e))

    def _handle_payment_failure(self, payment_intent: dict) -> None:
        pi_id = payment_intent["id"]
        logger.warning("Payment failed: %s", pi_id)

        try:
            payment = Payment.objects.get(stripe_payment_id=pi_id)
            payment.status = Payment.Status.FAILED
            payment.metadata = payment_intent
            payment.save(update_fields=["status", "metadata", "updated_at"])
        except Exception as e:
            logger.error("Error processing payment failure: %s", str(e))

    def _handle_refund(self, charge: dict) -> None:
        logger.info("Charge refunded: %s", charge["id"])
        # In production, match charge to payment and update accordingly


# =============================================================================
# Coupon ViewSet
# =============================================================================
class CouponViewSet(TenantViewSet):
    """CRUD for store coupons."""

    def get_serializer_class(self):
        if self.action == "list":
            return CouponListSerializer
        if self.action == "create":
            return CouponCreateSerializer
        return CouponDetailSerializer

    def get_permissions(self):
        if self.action in ("list", "retrieve", "validate"):
            return [permissions.IsAuthenticated()]
        return [IsStoreManagerOrAbove()]

    def get_queryset(self):
        return Coupon.objects.filter(store=self.request.store)

    def perform_create(self, serializer):
        serializer.save(store=self.request.store)

    @action(detail=False, methods=["post"], url_path="validate", permission_classes=[permissions.IsAuthenticated])
    def validate_coupon(self, request):
        """Validate a coupon code against a subtotal."""
        serializer = ValidateCouponSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        code = serializer.validated_data["coupon_code"]
        subtotal = float(serializer.validated_data["subtotal"])

        try:
            coupon = Coupon.objects.get(
                store=request.store,
                code__iexact=code,
            )
        except Coupon.DoesNotExist:
            return Response(
                {"success": False, "error": {"code": "not_found", "message": "Coupon not found."}},
                status=status.HTTP_404_NOT_FOUND,
            )

        is_valid, reason = coupon.can_use(request.user, subtotal)
        discount = coupon.calculate_discount(subtotal) if is_valid else 0

        return Response({
            "success": is_valid,
            "message": reason,
            "data": {
                "coupon_code": coupon.code,
                "discount_type": coupon.discount_type,
                "discount_value": str(coupon.discount_value),
                "discount_amount": discount,
            } if is_valid else None,
        })


# =============================================================================
# Staff Order Dashboard
# =============================================================================
class OrderDashboardView(APIView):
    """
    Order analytics dashboard for store staff/owners.
    Returns aggregate order stats.
    """
    permission_classes = [IsStoreStaffOrAbove]

    def get(self, request, store_pk=None):
        from django.utils import timezone
        from datetime import timedelta

        qs = Order.objects.filter(store=request.store)

        # Status counts
        status_counts = qs.values("status").annotate(count=Count("id"))
        status_map = {item["status"]: item["count"] for item in status_counts}

        # Revenue (confirmed + processing + shipped + delivered)
        revenue_qs = qs.filter(
            status__in=[
                Order.Status.CONFIRMED,
                Order.Status.PROCESSING,
                Order.Status.SHIPPED,
                Order.Status.DELIVERED,
            ]
        )

        # This month vs last month
        now = timezone.now()
        this_month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_month_start = (this_month_start - timedelta(days=1)).replace(day=1)

        this_month_revenue = revenue_qs.filter(
            created_at__gte=this_month_start
        ).aggregate(total=models.Sum("total"))["total"] or 0

        last_month_revenue = revenue_qs.filter(
            created_at__gte=last_month_start,
            created_at__lt=this_month_start,
        ).aggregate(total=models.Sum("total"))["total"] or 0

        return Response({
            "success": True,
            "data": {
                "total_orders": qs.count(),
                "status_counts": status_map,
                "this_month_revenue": float(this_month_revenue),
                "last_month_revenue": float(last_month_revenue),
                "pending_orders": status_map.get("pending", 0),
                "processing_orders": status_map.get("processing", 0),
            },
        })
