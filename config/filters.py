"""
Django REST Framework schema view with custom filtering.
"""
from drf_spectacular.extensions import OpenApiSerializerFilterExtension
from rest_framework.filters import BaseFilterBackend


class CustomFilterBackend(BaseFilterBackend):
    """
    Custom filter backend for consistent filtering behavior.
    """
    def filter_queryset(self, request, queryset, view):
        return queryset
