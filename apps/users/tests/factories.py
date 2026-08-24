"""
Factory for creating test users.
"""
import factory
from django.contrib.auth import get_user_model

User = get_user_model()


class UserFactory(factory.django.DjangoModelFactory):
    """Factory for creating test users."""

    class Meta:
        model = User
        django_get_or_create = ("email",)

    email = factory.Sequence(lambda n: f"user{n}@example.com")
    first_name = factory.Faker("first_name")
    last_name = factory.Faker("last_name")
    phone_number = factory.Faker("phone_number")
    role = User.Role.CUSTOMER
    is_active = True
    is_verified = True

    @factory.post_generation
    def password(self, create, extracted, **kwargs):
        password = extracted or "testpass123"
        self.set_password(password)
        if create:
            self.save()


class AdminUserFactory(UserFactory):
    """Factory for creating admin users."""

    role = User.Role.ADMIN
    is_staff = True
    is_superuser = True


class StoreOwnerFactory(UserFactory):
    """Factory for creating store owner users."""

    role = User.Role.STORE_OWNER


class StaffFactory(UserFactory):
    """Factory for creating staff users."""

    role = User.Role.STAFF
