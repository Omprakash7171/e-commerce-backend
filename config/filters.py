"""
Django REST Framework schema view with custom filtering.
"""
from rest_framework.filters import BaseFilterBackend


class CustomFilterBackend(BaseFilterBackend):
    """
    Custom filter backend for consistent filtering behavior.
    """
    def filter_queryset(self, request, queryset, view):
        return queryset
