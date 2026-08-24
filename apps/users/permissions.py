"""
Custom permissions for role-based access control.
"""
from typing import Any

from rest_framework.permissions import BasePermission


class IsAdmin(BasePermission):
    """Allow access only to admin users."""

    def has_permission(self, request, view) -> bool:
        return (
            request.user
            and request.user.is_authenticated
            and request.user.is_admin_role
        )


class IsStoreOwner(BasePermission):
    """Allow access only to store owners."""

    def has_permission(self, request, view) -> bool:
        return (
            request.user
            and request.user.is_authenticated
            and request.user.is_store_owner
        )


class IsStaff(BasePermission):
    """Allow access only to staff users."""

    def has_permission(self, request, view) -> bool:
        return (
            request.user
            and request.user.is_authenticated
            and request.user.role in ["staff", "store_owner", "admin"]
        )


class IsOwnerOrReadOnly(BasePermission):
    """
    Object-level permission:
    - Read: any authenticated user
    - Write: only the owner of the object
    """

    def has_object_permission(self, request, view, obj: Any) -> bool:
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return request.user and request.user.is_authenticated

        # Check if the object has an 'owner' or 'user' attribute
        if hasattr(obj, "user"):
            return obj.user == request.user
        if hasattr(obj, "owner"):
            return obj.owner == request.user
        return obj == request.user
