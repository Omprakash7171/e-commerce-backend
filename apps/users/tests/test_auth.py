"""
Tests for user authentication and registration.
"""
import json

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework import status
from rest_framework.test import APIClient

from .factories import AdminUserFactory, UserFactory

User = get_user_model()


class RegisterViewTest(TestCase):
    """Tests for the registration endpoint."""

    def setUp(self):
        self.client = APIClient()
        self.url = "/api/v1/auth/register/"
        self.valid_data = {
            "email": "newuser@example.com",
            "first_name": "John",
            "last_name": "Doe",
            "password": "StrongPass123!",
            "password_confirm": "StrongPass123!",
            "phone_number": "+1234567890",
        }

    def test_register_success(self):
        """Test successful user registration."""
        response = self.client.post(self.url, self.valid_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data["success"])
        self.assertIn("tokens", response.data["data"])
        self.assertIn("user", response.data["data"])
        self.assertEqual(User.objects.count(), 1)

    def test_register_with_mismatched_passwords(self):
        """Test registration with mismatched passwords."""
        data = self.valid_data.copy()
        data["password_confirm"] = "DifferentPass123!"
        response = self.client.post(self.url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_with_duplicate_email(self):
        """Test registration with existing email."""
        UserFactory(email="newuser@example.com")
        response = self.client.post(self.url, self.valid_data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_with_weak_password(self):
        """Test registration with weak password."""
        data = self.valid_data.copy()
        data["password"] = "123"
        data["password_confirm"] = "123"
        response = self.client.post(self.url, data, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


class LoginViewTest(TestCase):
    """Tests for the login endpoint."""

    def setUp(self):
        self.client = APIClient()
        self.url = "/api/v1/auth/login/"
        self.user = UserFactory(email="test@example.com", password="testpass123")

    def test_login_success(self):
        """Test successful login."""
        response = self.client.post(
            self.url,
            {"email": "test@example.com", "password": "testpass123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data["success"])
        self.assertIn("access", response.data["data"])
        self.assertIn("refresh", response.data["data"])

    def test_login_wrong_password(self):
        """Test login with wrong password."""
        response = self.client.post(
            self.url,
            {"email": "test@example.com", "password": "wrongpass"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_nonexistent_user(self):
        """Test login with non-existent user."""
        response = self.client.post(
            self.url,
            {"email": "nonexistent@example.com", "password": "testpass123"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class ProfileViewTest(TestCase):
    """Tests for the profile endpoint."""

    def setUp(self):
        self.client = APIClient()
        self.url = "/api/v1/auth/profile/"
        self.user = UserFactory(email="test@example.com", password="testpass123")
        self.client.force_authenticate(user=self.user)

    def test_get_profile(self):
        """Test retrieving user profile."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["email"], "test@example.com")

    def test_update_profile(self):
        """Test updating user profile."""
        response = self.client.patch(
            self.url,
            {"first_name": "Updated"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "Updated")

    def test_profile_requires_auth(self):
        """Test that profile requires authentication."""
        self.client.force_authenticate(user=None)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


class UserListViewTest(TestCase):
    """Tests for the user list endpoint (admin only)."""

    def setUp(self):
        self.client = APIClient()
        self.url = "/api/v1/users/"
        self.admin = AdminUserFactory(email="admin@example.com", password="adminpass123")
        self.user = UserFactory(email="user@example.com", password="userpass123")
        self.client.force_authenticate(user=self.admin)

    def test_admin_can_list_users(self):
        """Test that admin can list all users."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_non_admin_cannot_list_users(self):
        """Test that non-admin users cannot list all users."""
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
