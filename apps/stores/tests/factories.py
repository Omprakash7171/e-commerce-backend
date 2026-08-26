"""
Factory for creating test store data.
"""
import factory
from django.contrib.auth import get_user_model

from apps.users.tests.factories import StoreOwnerFactory, UserFactory

from ..models import Store, StoreConfig, StoreMember

User = get_user_model()


class StoreFactory(factory.django.DjangoModelFactory):
    """Factory for creating test stores."""

    class Meta:
        model = Store
        django_get_or_create = ("slug",)

    name = factory.Sequence(lambda n: f"Test Store {n}")
    slug = factory.Sequence(lambda n: f"test-store-{n}")
    description = factory.Faker("sentence")
    owner = factory.SubFactory(StoreOwnerFactory)
    email = factory.LazyAttribute(lambda o: f"contact@{o.slug}.com")
    currency = "USD"
    timezone = "UTC"
    status = Store.Status.ACTIVE
    is_active = True
    is_verified = True


class StoreMemberFactory(factory.django.DjangoModelFactory):
    """Factory for creating store members."""

    class Meta:
        model = StoreMember

    store = factory.SubFactory(StoreFactory)
    user = factory.SubFactory(UserFactory)
    role = StoreMember.Role.STAFF
    is_active = True


class StoreConfigFactory(factory.django.DjangoModelFactory):
    """Factory for creating store configs."""

    class Meta:
        model = StoreConfig

    store = factory.SubFactory(StoreFactory)
    key = factory.Sequence(lambda n: f"config_key_{n}")
    value = factory.LazyFunction(lambda: {"enabled": True})
