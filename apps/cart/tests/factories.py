"""
Factory for creating test cart and wishlist data.
"""
from decimal import Decimal

import factory

from apps.products.tests.factories import ProductFactory, ProductVariantFactory
from apps.stores.tests.factories import StoreFactory
from apps.users.tests.factories import UserFactory

from ..models import Cart, CartItem, Wishlist, WishlistItem


class CartFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Cart
        django_get_or_create = ("store", "user")

    store = factory.SubFactory(StoreFactory)
    user = factory.SubFactory(UserFactory)


class CartItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CartItem

    cart = factory.SubFactory(CartFactory)
    variant = factory.SubFactory(ProductVariantFactory)
    quantity = 1
    price_snapshot = Decimal("29.99")


class WishlistFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Wishlist
        django_get_or_create = ("store", "user")

    store = factory.SubFactory(StoreFactory)
    user = factory.SubFactory(UserFactory)


class WishlistItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = WishlistItem

    wishlist = factory.SubFactory(WishlistFactory)
    product = factory.SubFactory(ProductFactory)
