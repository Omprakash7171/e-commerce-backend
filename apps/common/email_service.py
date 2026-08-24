"""
Email notification service.

Centralizes all transactional email sending with template support.
Uses Django's email backend with async Celery tasks.
"""
import logging
from typing import Any

from django.conf import settings
from django.core.mail import EmailMultiAlternatives, send_mail
from django.template.loader import render_to_string

logger = logging.getLogger("apps")


class EmailService:
    """Service for sending transactional emails."""

    @staticmethod
    def _send(
        to_email: str,
        subject: str,
        template_name: str,
        context: dict[str, Any],
        from_email: str | None = None,
    ) -> bool:
        """
        Send an HTML email using a template.

        Args:
            to_email: Recipient email address
            subject: Email subject line
            template_name: Template path relative to templates/emails/
            context: Template context data
            from_email: Sender email (defaults to settings.DEFAULT_FROM_EMAIL)
        """
        try:
            from_email = from_email or settings.DEFAULT_FROM_EMAIL

            # Render HTML content
            html_content = render_to_string(
                f"emails/{template_name}.html",
                context,
            )

            # Render plain text fallback
            text_content = render_to_string(
                f"emails/{template_name}.txt",
                context,
            )

            msg = EmailMultiAlternatives(
                subject=subject,
                body=text_content,
                from_email=from_email,
                to=[to_email],
            )
            msg.attach_alternative(html_content, "text/html")
            msg.send(fail_silently=False)

            logger.info("Email sent: %s to %s", subject, to_email)
            return True

        except Exception as e:
            logger.error("Failed to send email '%s' to %s: %s", subject, to_email, str(e))
            return False

    # -------------------------------------------------------------------------
    # Order emails
    # -------------------------------------------------------------------------
    @classmethod
    def send_order_confirmation(cls, order) -> bool:
        return cls._send(
            to_email=order.user.email,
            subject=f"Order Confirmation - {order.order_number}",
            template_name="order_confirmation",
            context={
                "user": order.user,
                "order": order,
                "items": order.items.all(),
                "store": order.store,
            },
        )

    @classmethod
    def send_payment_received(cls, order) -> bool:
        return cls._send(
            to_email=order.user.email,
            subject=f"Payment Received - {order.order_number}",
            template_name="payment_received",
            context={
                "user": order.user,
                "order": order,
                "store": order.store,
            },
        )

    @classmethod
    def send_order_shipped(cls, order, tracking_number: str = "") -> bool:
        return cls._send(
            to_email=order.user.email,
            subject=f"Your Order Has Shipped! - {order.order_number}",
            template_name="order_shipped",
            context={
                "user": order.user,
                "order": order,
                "tracking_number": tracking_number,
                "store": order.store,
            },
        )

    @classmethod
    def send_order_delivered(cls, order) -> bool:
        return cls._send(
            to_email=order.user.email,
            subject=f"Order Delivered - {order.order_number}",
            template_name="order_delivered",
            context={
                "user": order.user,
                "order": order,
                "store": order.store,
            },
        )

    @classmethod
    def send_order_cancelled(cls, order, reason: str = "") -> bool:
        return cls._send(
            to_email=order.user.email,
            subject=f"Order Cancelled - {order.order_number}",
            template_name="order_cancelled",
            context={
                "user": order.user,
                "order": order,
                "reason": reason,
                "store": order.store,
            },
        )

    # -------------------------------------------------------------------------
    # User emails
    # -------------------------------------------------------------------------
    @classmethod
    def send_welcome(cls, user) -> bool:
        return cls._send(
            to_email=user.email,
            subject="Welcome to our E-Commerce Platform!",
            template_name="welcome",
            context={"user": user},
        )

    @classmethod
    def send_password_reset(cls, user, reset_url: str) -> bool:
        return cls._send(
            to_email=user.email,
            subject="Password Reset Request",
            template_name="password_reset",
            context={"user": user, "reset_url": reset_url},
        )

    # -------------------------------------------------------------------------
    # Store emails
    # -------------------------------------------------------------------------
    @classmethod
    def send_new_order_notification(cls, order) -> bool:
        """Notify store owner about a new order."""
        return cls._send(
            to_email=order.store.owner.email,
            subject=f"New Order Received! - {order.order_number}",
            template_name="store_new_order",
            context={
                "store": order.store,
                "order": order,
                "items": order.items.all(),
            },
        )

    @classmethod
    def send_new_review_notification(cls, review) -> bool:
        """Notify store owner about a new review."""
        return cls._send(
            to_email=review.store.owner.email,
            subject=f"New Review on {review.product.name}",
            template_name="store_new_review",
            context={
                "store": review.store,
                "review": review,
                "product": review.product,
            },
        )
