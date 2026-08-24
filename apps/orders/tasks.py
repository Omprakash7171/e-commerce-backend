"""
Celery tasks for order processing.

These run asynchronously in the background:
- send_order_confirmation_email: Send confirmation email after order creation
- process_order_timeout: Auto-cancel orders stuck in PENDING for > 30 min
- send_shipping_notification: Notify customer when order ships
"""
import logging
from celery import shared_task

logger = logging.getLogger("apps.orders")


@shared_task(bind=True, max_retries=3)
def send_order_confirmation_email(self, order_id: str) -> None:
    """Send order confirmation email to the customer."""
    from apps.orders.models import Order
    from django.core.mail import send_mail
    from django.template.loader import render_to_string

    try:
        order = Order.objects.select_related("user", "store").get(id=order_id)

        # In production, use a proper email template
        subject = f"Order Confirmation - {order.order_number}"
        message = (
            f"Thank you for your order!\n\n"
            f"Order Number: {order.order_number}\n"
            f"Total: ${order.total}\n"
            f"Status: {order.get_status_display()}\n\n"
            f"You will receive another email when your order ships."
        )

        send_mail(
            subject=subject,
            message=message,
            from_email="noreply@ecommerce.com",
            recipient_list=[order.user.email],
            fail_silently=False,
        )

        logger.info("Order confirmation email sent: %s", order.order_number)

    except Exception as exc:
        logger.error("Failed to send order confirmation email: %s", str(exc))
        self.retry(countdown=60, exc=exc)


@shared_task
def process_order_timeout() -> None:
    """
    Auto-cancel orders stuck in PENDING for more than 30 minutes.
    Run via Celery Beat every 10 minutes.
    """
    from apps.orders.models import Order
    from apps.orders.services.order_service import OrderService
    from django.utils import timezone
    from datetime import timedelta

    timeout = timezone.now() - timedelta(minutes=30)
    stale_orders = Order.objects.filter(
        status=Order.Status.PENDING,
        created_at__lt=timeout,
    )

    for order in stale_orders:
        try:
            OrderService.cancel_order(order, reason="Auto-cancelled: payment timeout")
            logger.info("Auto-cancelled stale order: %s", order.order_number)
        except Exception as exc:
            logger.error("Failed to auto-cancel order %s: %s", order.order_number, str(exc))


@shared_task(bind=True, max_retries=3)
def send_shipping_notification(self, order_id: str, tracking_number: str = "") -> None:
    """Send shipping notification email to the customer."""
    from apps.orders.models import Order
    from django.core.mail import send_mail

    try:
        order = Order.objects.select_related("user").get(id=order_id)

        subject = f"Your Order Has Shipped! - {order.order_number}"
        message = (
            f"Great news! Your order has been shipped.\n\n"
            f"Order Number: {order.order_number}\n"
        )
        if tracking_number:
            message += f"Tracking Number: {tracking_number}\n"
        message += "\nThank you for shopping with us!"

        send_mail(
            subject=subject,
            message=message,
            from_email="noreply@ecommerce.com",
            recipient_list=[order.user.email],
            fail_silently=False,
        )

        logger.info("Shipping notification sent: %s", order.order_number)

    except Exception as exc:
        logger.error("Failed to send shipping notification: %s", str(exc))
        self.retry(countdown=60, exc=exc)
