"""
Factory for creating test order data.
"""
import factory
from decimal import Decimal
from datetime import timedelta

from django.utils import timezone

from apps.products.tests.factories import ProductFactory, ProductVariantFactory
from apps.stores.tests.factories import StoreFactory
from apps.users.tests.factories import UserFactory

from ..models import Coupon, CouponUsage, Order, OrderItem, Payment


class CouponFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Coupon

    store = factory.SubFactory(StoreFactory)
    code = factory.Sequence(lambda n: f"COUPON{n}")
    discount_type = Coupon.DiscountType.PERCENTAGE
    discount_value = Decimal("10")
    min_order_amount = Decimal("0")
    max_uses = 100
    max_uses_per_user = 1
    is_active = True
    valid_from = factory.LazyFunction(lambda: timezone.now() - timedelta(days=1))
    valid_until = factory.LazyFunction(lambda: timezone.now() + timedelta(days=30))


class OrderFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Order

    store = factory.SubFactory(StoreFactory)
    user = factory.SubFactory(UserFactory)
    order_number = factory.Sequence(lambda n: f"ORD-TEST-{n:06d}")
    status = Order.Status.PENDING
    subtotal = Decimal("100.00")
    discount = Decimal("0")
    tax = Decimal("8.00")
    shipping_cost = Decimal("0")
    total = Decimal("108.00")
    currency = "USD"
    shipping_address = factory.LazyFunction(lambda: {
        "line1": "123 Test St",
        "city": "Testville",
        "state": "TS",
        "postal_code": "12345",
        "country": "US",
    })


class OrderItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OrderItem

    order = factory.SubFactory(OrderFactory)
    variant = factory.SubFactory(ProductVariantFactory)
    product_name = "Test Product"
    variant_name = "Default"
    sku = "TEST-SKU"
    price = Decimal("50.00")
    quantity = 2
    line_total = Decimal("100.00")


class PaymentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Payment

    store = factory.SubFactory(StoreFactory)
    order = factory.SubFactory(OrderFactory)
    amount = Decimal("108.00")
    currency = "USD"
    status = Payment.Status.PENDING
