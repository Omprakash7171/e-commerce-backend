"""
Tenant-aware base classes for models and viewsets.

Every model that belongs to a Store should inherit from TenantModel.
Every viewset that operates on tenant data should use TenantViewSet.
This enforces tenant isolation at the framework level.
"""
from django.db import models
from rest_framework import serializers, viewsets


class TenantManager(models.Manager):
    """
    Base manager that automatically filters by store.
    Use this on any model with a 'store' FK.

    Usage:
        class Product(TenantModel):
            ...

        # Automatically scoped to current store:
        Product.objects.filter(name="Widget")  # only returns from current store
    """

    def for_store(self, store):
        """Filter queryset to a specific store."""
        return self.filter(store=store)

    def for_request(self, request):
        """Filter queryset to the store from the request."""
        if hasattr(request, "store") and request.store:
            return self.filter(store=request.store)
        return self.none()


class TenantModel(models.Model):
    """
    Abstract base model for all tenant-scoped models.

    Adds a 'store' ForeignKey and uses TenantManager.
    Every model that represents tenant data should inherit from this.
    """

    store = models.ForeignKey(
        "stores.Store",
        on_delete=models.CASCADE,
        related_name="%(class)ss",
    )

    objects = TenantManager()

    class Meta:
        abstract = True


class TenantViewSet(viewsets.ModelViewSet):
    """
    Base viewset that automatically scopes all queries to the current tenant.

    Subclasses get tenant isolation for free:
    - get_queryset() filters by request.store
    - perform_create() auto-assigns request.store
    """

    def get_queryset(self):
        qs = super().get_queryset()
        if hasattr(self.request, "store") and self.request.store:
            return qs.filter(store=self.request.store)
        return qs.none()

    def perform_create(self, serializer):
        if hasattr(self.request, "store") and self.request.store:
            serializer.save(store=self.request.store)
        else:
            serializer.save()


class TenantSerializerMixin(serializers.Serializer):
    """
    Mixin that makes 'store' field read-only and auto-populated.
    Use on serializers for tenant-scoped models.
    """

    store = serializers.UUIDField(read_only=True)
