"""
URL configuration for search endpoints.
"""
from django.urls import path

from . import search_views

app_name = "search"

urlpatterns = [
    path("products/", search_views.ProductSearchView.as_view(), name="product-search"),
    path("suggestions/", search_views.SearchSuggestionsView.as_view(), name="search-suggestions"),
]
