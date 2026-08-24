"""
Factory for creating test review data.
"""
import factory

from apps.products.tests.factories import ProductFactory
from apps.stores.tests.factories import StoreFactory
from apps.users.tests.factories import UserFactory

from ..models import Review, ReviewVote


class ReviewFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Review

    store = factory.SubFactory(StoreFactory)
    product = factory.SubFactory(ProductFactory)
    user = factory.SubFactory(UserFactory)
    rating = 5
    title = factory.Faker("sentence")
    body = factory.Faker("paragraph")
    is_approved = True
    is_verified = False


class ReviewVoteFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ReviewVote

    store = factory.SubFactory(StoreFactory)
    review = factory.SubFactory(ReviewFactory)
    user = factory.SubFactory(UserFactory)
    vote_type = ReviewVote.VoteType.HELPFUL
