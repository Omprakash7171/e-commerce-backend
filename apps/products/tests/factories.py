"""
Factory for creating test product catalog data.
"""
import factory
from decimal import Decimal

from apps.stores.tests.factories import StoreFactory

from ..models import Brand, Category, Inventory, Product, ProductImage, ProductVariant


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category
        django_get_or_create = ("store", "slug")

    store = factory.SubFactory(StoreFactory)
    name = factory.Sequence(lambda n: f"Category {n}")
    slug = factory.Sequence(lambda n: f"category-{n}")
    is_active = True
    sort_order = 0


class BrandFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Brand
        django_get_or_create = ("store", "slug")

    store = factory.SubFactory(StoreFactory)
    name = factory.Sequence(lambda n: f"Brand {n}")
    slug = factory.Sequence(lambda n: f"brand-{n}")
    is_active = True


class ProductFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Product
        django_get_or_create = ("store", "slug")

    store = factory.SubFactory(StoreFactory)
    name = factory.Sequence(lambda n: f"Product {n}")
    slug = factory.Sequence(lambda n: f"product-{n}")
    price = Decimal("29.99")
    sku = factory.Sequence(lambda n: f"SKU-{n:06d}")
    is_active = True
    is_featured = False


class ProductVariantFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProductVariant
        django_get_or_create = ("product", "sku")

    product = factory.SubFactory(ProductFactory)
    name = factory.Sequence(lambda n: f"Variant {n}")
    sku = factory.Sequence(lambda n: f"VAR-{n:06d}")
    price = Decimal("29.99")
    is_active = True


class InventoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Inventory

    variant = factory.SubFactory(ProductVariantFactory)
    quantity = 100
    reserved = 0
    low_stock_threshold = 5
    allow_backorder = False
