"""
Tests for Store CRUD, membership, and tenant isolation.
"""
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from apps.users.tests.factories import AdminUserFactory, StoreOwnerFactory, UserFactory

from ..models import StoreMember
from .factories import StoreFactory, StoreMemberFactory

User = get_user_model()


class StoreViewSetTest(TestCase):
    """Tests for Store CRUD operations."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.other_owner = StoreOwnerFactory(email="other@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="my-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.admin = AdminUserFactory(email="admin@example.com", password="pass1234")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

    def test_create_store(self):
        """Test creating a new store."""
        data = {
            "name": "New Store",
            "description": "A brand new store",
            "email": "hello@newstore.com",
            "currency": "USD",
        }
        response = self.client.post("/api/v1/stores/", data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["name"], "New Store")
        self.assertTrue(response.data["slug"])
        # Owner is automatically added as StoreMember
        self.assertEqual(StoreMember.objects.filter(store__name="New Store").count(), 1)

    def test_list_my_stores(self):
        """Test listing stores the user owns/is a member of."""
        response = self.client.get("/api/v1/stores/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["slug"], "my-store")

    def test_store_detail(self):
        """Test retrieving a specific store."""
        response = self.client.get(f"/api/v1/stores/{self.store.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], self.store.name)

    def test_update_store_as_owner(self):
        """Test that the owner can update the store."""
        response = self.client.patch(
            f"/api/v1/stores/{self.store.id}/",
            {"name": "Updated Store"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.store.refresh_from_db()
        self.assertEqual(self.store.name, "Updated Store")

    def test_other_owner_cannot_update(self):
        """Test that another store owner cannot update this store."""
        self.client.force_authenticate(user=self.other_owner)
        response = self.client.patch(
            f"/api/v1/stores/{self.store.id}/",
            {"name": "Hacked Store"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_delete_store_as_owner(self):
        """Test that the owner can soft-delete the store."""
        response = self.client.delete(f"/api/v1/stores/{self.store.id}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.store.refresh_from_db()
        self.assertFalse(self.store.is_active)

    def test_unauthenticated_cannot_create(self):
        """Test that unauthenticated users cannot create stores."""
        self.client.force_authenticate(user=None)
        response = self.client.post(
            "/api/v1/stores/",
            {"name": "Hack Store"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_admin_can_list_all_stores(self):
        """Test that admin can see all stores."""
        self.client.force_authenticate(user=self.admin)
        StoreFactory(owner=self.other_owner, slug="other-store")
        response = self.client.get("/api/v1/stores/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 2)  # Both stores visible to admin


class StoreMemberTest(TestCase):
    """Tests for store membership management."""

    def setUp(self):
        self.client = APIClient()
        self.owner = StoreOwnerFactory(email="owner@example.com", password="pass1234")
        self.staff = UserFactory(email="staff@example.com", password="pass1234")
        self.store = StoreFactory(owner=self.owner, slug="member-test-store")
        StoreMemberFactory(store=self.store, user=self.owner, role="owner")
        self.client.force_authenticate(user=self.owner)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store.id))

    def test_add_member(self):
        """Test adding a member to a store."""
        data = {"email": "staff@example.com", "role": "staff"}
        response = self.client.post(
            f"/api/v1/stores/{self.store.id}/members/add/",
            data,
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            StoreMember.objects.filter(store=self.store).count(), 2  # owner + staff
        )

    def test_add_duplicate_member(self):
        """Test that adding the same member twice fails."""
        StoreMemberFactory(store=self.store, user=self.staff)
        data = {"email": "staff@example.com", "role": "staff"}
        response = self.client.post(
            f"/api/v1/stores/{self.store.id}/members/add/",
            data,
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_list_members(self):
        """Test listing store members."""
        StoreMemberFactory(store=self.store, user=self.staff)
        response = self.client.get(f"/api/v1/stores/{self.store.id}/members/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data["results"]), 2)  # owner + staff

    def test_deactivate_member(self):
        """Test deactivating a member."""
        member = StoreMemberFactory(store=self.store, user=self.staff)
        response = self.client.post(
            f"/api/v1/stores/{self.store.id}/members/{member.id}/deactivate/"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        member.refresh_from_db()
        self.assertFalse(member.is_active)


class TenantIsolationTest(TestCase):
    """Tests for tenant data isolation between stores."""

    def setUp(self):
        self.client = APIClient()
        self.owner_a = StoreOwnerFactory(email="ownerA@example.com", password="pass1234")
        self.owner_b = StoreOwnerFactory(email="ownerB@example.com", password="pass1234")
        self.store_a = StoreFactory(owner=self.owner_a, slug="store-a")
        self.store_b = StoreFactory(owner=self.owner_b, slug="store-b")
        StoreMemberFactory(store=self.store_a, user=self.owner_a, role="owner")
        StoreMemberFactory(store=self.store_b, user=self.owner_b, role="owner")

    def test_stores_are_isolated(self):
        """Test that owners can only see their own stores."""
        self.client.force_authenticate(user=self.owner_a)
        response = self.client.get("/api/v1/stores/")
        self.assertEqual(len(response.data["results"]), 1)
        self.assertEqual(response.data["results"][0]["slug"], "store-a")

    def test_header_tenant_resolution(self):
        """Test tenant resolution via X-Tenant-ID header."""
        self.client.force_authenticate(user=self.owner_a)
        self.client.credentials(HTTP_X_TENANT_ID=str(self.store_a.id))
        # The middleware sets request.store, which is used by tenant-scoped views
        response = self.client.get("/api/v1/stores/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
