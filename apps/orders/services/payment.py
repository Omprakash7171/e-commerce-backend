"""
Stripe payment service.

Handles PaymentIntent creation, webhook verification, and refund processing.
Uses Stripe API in sandbox mode (test keys).

Flow:
1. create_payment_intent() → creates a PaymentIntent, returns client_secret
2. Frontend uses client_secret with Stripe.js to confirm payment
3. Stripe sends webhook → confirm_payment() updates order & payment status
4. process_refund() → creates a refund via Stripe API
"""
import logging
from decimal import Decimal

import stripe
from django.conf import settings

logger = logging.getLogger("apps.orders")

# Configure Stripe
stripe.api_key = settings.STRIPE_SECRET_KEY


class PaymentService:
    """Service class for Stripe payment operations."""

    @staticmethod
    def create_payment_intent(
        order,
        amount: Decimal,
        currency: str = "usd",
        metadata: dict | None = None,
    ) -> dict:
        """
        Create a Stripe PaymentIntent for an order.

        Returns:
            {
                "payment_intent_id": "pi_xxx",
                "client_secret": "pi_xxx_secret_xxx",
                "amount": 5000,  # in cents
                "currency": "usd",
            }
        """
        try:
            # Stripe expects amount in cents
            amount_cents = int(amount * 100)

            intent = stripe.PaymentIntent.create(
                amount=amount_cents,
                currency=currency,
                metadata={
                    "order_id": str(order.id),
                    "order_number": order.order_number,
                    "store_id": str(order.store_id),
                    **(metadata or {}),
                },
                automatic_payment_methods={"enabled": True},
            )

            logger.info(
                "PaymentIntent created: %s for order %s ($%s)",
                intent.id,
                order.order_number,
                amount,
            )

            return {
                "payment_intent_id": intent.id,
                "client_secret": intent.client_secret,
                "amount": amount_cents,
                "currency": currency,
            }

        except stripe.error.StripeError as e:
            logger.error("Stripe PaymentIntent creation failed: %s", str(e))
            raise PaymentError(f"Payment initialization failed: {str(e)}") from e

    @staticmethod
    def confirm_payment(payment_intent_id: str) -> dict:
        """
        Confirm a payment (called from webhook or manually).
        Returns payment details from Stripe.
        """
        try:
            intent = stripe.PaymentIntent.retrieve(payment_intent_id)
            return {
                "status": intent.status,
                "amount": intent.amount,
                "currency": intent.currency,
                "payment_method": intent.payment_method,
                "metadata": intent.metadata,
            }
        except stripe.error.StripeError as e:
            logger.error("Stripe PaymentIntent retrieval failed: %s", str(e))
            raise PaymentError(f"Payment confirmation failed: {str(e)}") from e

    @staticmethod
    def process_refund(
        payment_intent_id: str,
        amount: Decimal | None = None,
        reason: str = "requested_by_customer",
    ) -> dict:
        """
        Process a full or partial refund.

        Args:
            payment_intent_id: The Stripe PaymentIntent to refund
            amount: Partial refund amount (None = full refund)
            reason: Stripe refund reason
        """
        try:
            refund_data = {
                "payment_intent": payment_intent_id,
                "reason": reason,
            }

            if amount is not None:
                # Partial refund — amount in cents
                refund_data["amount"] = int(amount * 100)

            refund = stripe.Refund.create(**refund_data)

            logger.info(
                "Refund processed: %s for PaymentIntent %s ($%s)",
                refund.id,
                payment_intent_id,
                amount or "full",
            )

            return {
                "refund_id": refund.id,
                "status": refund.status,
                "amount": refund.amount,
            }

        except stripe.error.StripeError as e:
            logger.error("Stripe refund failed: %s", str(e))
            raise PaymentError(f"Refund processing failed: {str(e)}") from e

    @staticmethod
    def verify_webhook_signature(payload: bytes, sig_header: str) -> dict:
        """
        Verify a Stripe webhook signature and return the event.
        Raises PaymentError if verification fails.
        """
        try:
            event = stripe.Webhook.construct_event(
                payload,
                sig_header,
                settings.STRIPE_WEBHOOK_SECRET,
            )
            return event
        except stripe.error.SignatureVerificationError as e:
            logger.warning("Webhook signature verification failed: %s", str(e))
            raise PaymentError("Invalid webhook signature.") from e
        except ValueError as e:
            logger.warning("Invalid webhook payload: %s", str(e))
            raise PaymentError("Invalid webhook payload.") from e


class PaymentError(Exception):
    """Custom exception for payment-related errors."""
    pass
