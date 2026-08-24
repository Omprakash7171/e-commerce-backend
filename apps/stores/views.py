"""
Views for Store management and membership.
"""
import logging

from django.db import transaction
from django.db.models import Count, Q
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Store, StoreConfig, StoreMember
from .permissions import (
    IsStoreManagerOrAbove,
    IsStoreMemberReadOnly,
    IsStoreOwner,
    IsStoreStaffOrAbove,
)
from .serializers import (
    AddMemberSerializer,
    StoreConfigSerializer,
    StoreCreateSerializer,
    StoreDetailSerializer,
    StoreListSerializer,
    StoreMemberSerializer,
)

logger = logging.getLogger("apps.stores")


# =============================================================================
# Store CRUD
# =============================================================================
class StoreViewSet(viewsets.ModelViewSet):
    """
    ViewSet for managing stores.

    Endpoints:
    - GET    /api/v1/stores/              → List user's stores
    - POST   /api/v1/stores/              → Create a new store
    - GET    /api/v1/stores/{id}/         → Store detail
    - PUT    /api/v1/stores/{id}/         → Update store (owner/manager)
    - DELETE /api/v1/stores/{id}/         → Delete store (owner only)
    """

    def get_serializer_class(self):
        if self.action == "create":
            return StoreCreateSerializer
        if self.action == "list":
            return StoreListSerializer
        return StoreDetailSerializer

    def get_queryset(self):
        """
        Return stores where the current user is a member.
        Admin sees all stores.
        """
        user = self.request.user
        if not user.is_authenticated:
            return Store.objects.none()

        if user.is_admin_role:
            return Store.objects.all()

        # Return stores where user is a member
        member_store_ids = StoreMember.objects.filter(
            user=user,
            is_active=True,
        ).values_list("store_id", flat=True)

        return Store.objects.filter(id__in=member_store_ids).annotate(
            member_count=Count("members", filter=Q(members__is_active=True))
        )

    def get_permissions(self):
        if self.action == "create":
            return [permissions.IsAuthenticated()]
        if self.action in ("destroy",):
            return [IsStoreOwner()]
        if self.action in ("update", "partial_update"):
            return [IsStoreManagerOrAbove()]
        return [permissions.IsAuthenticated()]

    def perform_create(self, serializer):
        """Automatically set the owner to the current user."""
        store = serializer.save(owner=self.request.user)
        logger.info("Store created: %s by %s", store.name, self.request.user.email)

    def perform_destroy(self, instance):
        """Soft-delete: deactivate instead of hard delete."""
        instance.is_active = False
        instance.save()
        logger.info("Store deactivated: %s by %s", instance.name, self.request.user.email)


# =============================================================================
# Public Store View (marketplace)
# =============================================================================
class StorePublicListView(generics.ListAPIView):
    """
    Public endpoint to browse verified, active stores.
    No authentication required.
    """
    queryset = Store.objects.active().annotate(
        member_count=Count("members", filter=Q(members__is_active=True))
    )
    serializer_class = StoreListSerializer
    permission_classes = [permissions.AllowAny]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at"]
    ordering = ["-created_at"]


class StorePublicDetailView(generics.RetrieveAPIView):
    """
    Public endpoint to view a specific store's public info.
    """
    queryset = Store.objects.active()
    serializer_class = StoreListSerializer
    permission_classes = [permissions.AllowAny]
    lookup_field = "slug"


# =============================================================================
# Store Membership Management
# =============================================================================
class StoreMemberViewSet(viewsets.ModelViewSet):
    """
    Manage store members.

    Endpoints:
    - GET    /api/v1/stores/{store_pk}/members/      → List members
    - POST   /api/v1/stores/{store_pk}/members/      → Add member (owner/manager)
    - GET    /api/v1/stores/{store_pk}/members/{id}/  → Member detail
    - PATCH  /api/v1/stores/{store_pk}/members/{id}/  → Update role
    - DELETE /api/v1/stores/{store_pk}/members/{id}/  → Remove member
    """

    serializer_class = StoreMemberSerializer

    def get_queryset(self):
        return StoreMember.objects.filter(
            store_id=self.kwargs["store_pk"],
            is_active=True,
        )

    def get_permissions(self):
        if self.action in ("list", "retrieve"):
            return [IsStoreMemberReadOnly()]
        if self.action == "create":
            return [IsStoreManagerOrAbove()]
        if self.action in ("update", "partial_update"):
            return [IsStoreOwner()]
        if self.action == "destroy":
            return [IsStoreOwner()]
        return [IsStoreOwner()]

    @action(detail=False, methods=["post"], permission_classes=[IsStoreManagerOrAbove])
    def add(self, request, store_pk=None):
        """Add a member to the store by email."""
        serializer = AddMemberSerializer(
            data=request.data,
            context={"store_id": store_pk, "store": Store.objects.get(pk=store_pk)},
        )
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data["user"]
        role = serializer.validated_data["role"]

        member = StoreMember.objects.create(
            store_id=store_pk,
            user=user,
            role=role,
        )

        return Response(
            StoreMemberSerializer(member).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], permission_classes=[IsStoreOwner()])
    def deactivate(self, request, store_pk=None, pk=None):
        """Deactivate a store member."""
        member = self.get_object()
        member.is_active = False
        member.save()

        return Response(
            {"success": True, "message": "Member deactivated."},
            status=status.HTTP_200_OK,
        )


# =============================================================================
# Store Configuration
# =============================================================================
class StoreConfigViewSet(viewsets.ModelViewSet):
    """
    Manage store configuration (key-value settings).

    Endpoints:
    - GET    /api/v1/stores/{store_pk}/config/      → List configs
    - POST   /api/v1/stores/{store_pk}/config/      → Set config
    - GET    /api/v1/stores/{store_pk}/config/{id}/  → Config detail
    - PUT    /api/v1/stores/{store_pk}/config/{id}/  → Update config
    - DELETE /api/v1/stores/{store_pk}/config/{id}/  → Delete config
    """

    serializer_class = StoreConfigSerializer
    permission_classes = [IsStoreManagerOrAbove]

    def get_queryset(self):
        return StoreConfig.objects.filter(store_id=self.kwargs["store_pk"])


# =============================================================================
# "My Stores" convenience view
# =============================================================================
class MyStoresView(APIView):
    """
    Get all stores the current user is a member of.
    """

    def get(self, request):
        store_ids = StoreMember.objects.filter(
            user=request.user,
            is_active=True,
        ).values_list("store_id", flat=True)

        stores = Store.objects.filter(id__in=store_ids).annotate(
            member_count=Count("members", filter=Q(members__is_active=True))
        )

        return Response(
            StoreListSerializer(stores, many=True).data,
            status=status.HTTP_200_OK,
        )
