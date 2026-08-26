"""
Permissions for the stores app.
Handles store-level access control based on membership role.
"""
from typing import Any

from rest_framework.permissions import BasePermission

from .models import StoreMember


class IsStoreOwner(BasePermission):
    """
    Allow access only if the user is the owner of the store.
    Uses the store from the URL kwargs or the object's store FK.
    """

    def has_permission(self, request, view) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False

        store_id = view.kwargs.get("store_pk") or view.kwargs.get("pk")
        if not store_id:
            if hasattr(request, "store") and request.store:
                store_id = str(request.store.id)
            else:
                return True  # Let object-level permission handle it

        return StoreMember.objects.filter(
            store_id=store_id,
            user=request.user,
            role=StoreMember.Role.OWNER,
            is_active=True,
        ).exists()

    def has_object_permission(self, request, view, obj: Any) -> bool:
        store = getattr(obj, "store", obj)
        return StoreMember.objects.filter(
            store=store,
            user=request.user,
            role=StoreMember.Role.OWNER,
            is_active=True,
        ).exists()


class IsStoreManagerOrAbove(BasePermission):
    """
    Allow access to store owners and managers.
    Used for operations that need elevated privileges but not owner-only.
    """

    def has_permission(self, request, view) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False

        store_id = view.kwargs.get("store_pk") or view.kwargs.get("pk")
        if not store_id:
            if hasattr(request, "store") and request.store:
                store_id = str(request.store.id)
            else:
                return True

        return StoreMember.objects.filter(
            store_id=store_id,
            user=request.user,
            role__in=[StoreMember.Role.OWNER, StoreMember.Role.MANAGER],
            is_active=True,
        ).exists()


class IsStoreStaffOrAbove(BasePermission):
    """
    Allow access to any active store member (staff, manager, owner).
    Used for general store operations like creating products.
    """

    def has_permission(self, request, view) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False

        store_id = view.kwargs.get("store_pk") or view.kwargs.get("pk")
        if not store_id:
            if hasattr(request, "store") and request.store:
                store_id = str(request.store.id)
            else:
                return True

        return StoreMember.objects.filter(
            store_id=store_id,
            user=request.user,
            is_active=True,
        ).exists()


class IsStoreMemberReadOnly(BasePermission):
    """
    Read-only access for any active store member.
    Write access only for staff and above.
    """

    def has_permission(self, request, view) -> bool:
        if not (request.user and request.user.is_authenticated):
            return False

        store_id = view.kwargs.get("store_pk") or view.kwargs.get("pk")
        if not store_id:
            if hasattr(request, "store") and request.store:
                store_id = str(request.store.id)
            else:
                return False

        is_member = StoreMember.objects.filter(
            store_id=store_id,
            user=request.user,
            is_active=True,
        ).exists()

        if not is_member:
            return False

        # Read operations allowed for all members
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return True

        # Write operations require staff+
        return StoreMember.objects.filter(
            store_id=store_id,
            user=request.user,
            role__in=[
                StoreMember.Role.OWNER,
                StoreMember.Role.MANAGER,
                StoreMember.Role.STAFF,
            ],
            is_active=True,
        ).exists()
