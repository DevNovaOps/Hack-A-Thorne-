"""Tests for custom User model, role-based permissions, and JWT authentication APIs."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient, APIRequestFactory, APITestCase

from apps.accounts.models import UserRole
from apps.accounts.permissions import (
    IsAdmin,
    IsAdminOrGovernment,
    IsEmployer,
    IsGovernment,
    IsInstitute,
    IsOwnerOrAdmin,
    IsStudent,
    IsTrainer,
    RoleBasedPermission,
    require_roles,
)

User = get_user_model()


class CustomUserModelTests(TestCase):
    """Verify custom User model creation, roles, and normalization."""

    def test_create_user_normalizes_email_and_defaults_to_student(self):
        user = User.objects.create_user(
            email="Student.One@Example.COM",
            password="StrongPassword123!",
            full_name="Student One",
        )
        self.assertEqual(user.email, "student.one@example.com")
        self.assertEqual(user.role, UserRole.STUDENT)
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
        self.assertTrue(user.check_password("StrongPassword123!"))

    def test_create_superuser_sets_admin_role_and_flags(self):
        admin = User.objects.create_superuser(
            email="admin@example.com",
            password="StrongAdminPassword123!",
            full_name="Platform Admin",
        )
        self.assertEqual(admin.role, UserRole.ADMIN)
        self.assertTrue(admin.is_staff)
        self.assertTrue(admin.is_superuser)
        self.assertTrue(admin.is_verified)

    def test_all_expected_roles_exist(self):
        expected = {"ADMIN", "GOVERNMENT", "INSTITUTE", "EMPLOYER", "TRAINER", "STUDENT"}
        self.assertEqual(set(UserRole.values), expected)


class RolePermissionTests(TestCase):
    """Verify role-based and object-ownership permission classes."""

    def setUp(self):
        self.factory = APIRequestFactory()
        self.users = {
            role: User.objects.create_user(
                email=f"{role.lower()}@example.com",
                password="StrongPassword123!",
                full_name=f"{role.title()} User",
                role=role,
            )
            for role in UserRole.values
        }

    def _check_perm(self, perm_cls, user) -> bool:
        request = self.factory.get("/")
        request.user = user
        return perm_cls().has_permission(request, view=object())

    def test_single_role_permissions(self):
        mapping = [
            (IsAdmin, UserRole.ADMIN),
            (IsGovernment, UserRole.GOVERNMENT),
            (IsInstitute, UserRole.INSTITUTE),
            (IsEmployer, UserRole.EMPLOYER),
            (IsTrainer, UserRole.TRAINER),
            (IsStudent, UserRole.STUDENT),
        ]
        for perm_cls, allowed_role in mapping:
            for role, user in self.users.items():
                expected = role == allowed_role
                self.assertEqual(
                    self._check_perm(perm_cls, user),
                    expected,
                    f"{perm_cls.__name__} failed for role {role}",
                )

    def test_combined_role_permissions(self):
        self.assertTrue(self._check_perm(IsAdminOrGovernment, self.users[UserRole.ADMIN]))
        self.assertTrue(self._check_perm(IsAdminOrGovernment, self.users[UserRole.GOVERNMENT]))
        self.assertFalse(self._check_perm(IsAdminOrGovernment, self.users[UserRole.EMPLOYER]))

        custom_perm = require_roles(UserRole.INSTITUTE, UserRole.TRAINER)
        self.assertTrue(self._check_perm(custom_perm, self.users[UserRole.INSTITUTE]))
        self.assertTrue(self._check_perm(custom_perm, self.users[UserRole.TRAINER]))
        self.assertFalse(self._check_perm(custom_perm, self.users[UserRole.STUDENT]))

    def test_view_allowed_roles_attribute(self):
        class DummyView:
            allowed_roles = (UserRole.EMPLOYER, UserRole.GOVERNMENT)

        request = self.factory.get("/")
        request.user = self.users[UserRole.EMPLOYER]
        self.assertTrue(RoleBasedPermission().has_permission(request, DummyView()))

        request.user = self.users[UserRole.STUDENT]
        self.assertFalse(RoleBasedPermission().has_permission(request, DummyView()))

    def test_inactive_user_is_denied(self):
        student = self.users[UserRole.STUDENT]
        student.is_active = False
        self.assertFalse(self._check_perm(IsStudent, student))

    def test_owner_or_admin_object_permission(self):
        perm = IsOwnerOrAdmin()
        request = self.factory.get("/")
        student = self.users[UserRole.STUDENT]
        other = self.users[UserRole.TRAINER]
        admin = self.users[UserRole.ADMIN]

        request.user = student
        self.assertTrue(perm.has_object_permission(request, object(), student))
        self.assertFalse(perm.has_object_permission(request, object(), other))

        request.user = admin
        self.assertTrue(perm.has_object_permission(request, object(), student))


class AuthAPITests(APITestCase):
    """Integration tests for JWT auth endpoints and Swagger schema generation."""

    def setUp(self):
        self.client = APIClient()
        self.register_url = reverse("accounts:register")
        self.login_url = reverse("accounts:login")
        self.refresh_url = reverse("accounts:token-refresh")
        self.profile_url = reverse("accounts:profile")
        self.logout_url = reverse("accounts:logout")

    def test_register_login_refresh_profile_and_logout_flow(self):
        # 1. Register
        register_payload = {
            "email": "employer@example.com",
            "full_name": "Acme Hiring Lead",
            "phone_number": "+919876543210",
            "role": UserRole.EMPLOYER,
            "password": "StrongPassword123!",
            "password_confirm": "StrongPassword123!",
        }
        res = self.client.post(self.register_url, register_payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["user"]["role"], UserRole.EMPLOYER)
        self.assertIn("access", res.data["tokens"])
        self.assertIn("refresh", res.data["tokens"])

        # 2. Login
        login_res = self.client.post(
            self.login_url,
            {"email": "employer@example.com", "password": "StrongPassword123!"},
            format="json",
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        access_token = login_res.data["access"]
        refresh_token = login_res.data["refresh"]
        self.assertEqual(login_res.data["user"]["email"], "employer@example.com")

        # 3. Profile GET & PATCH
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        profile_res = self.client.get(self.profile_url)
        self.assertEqual(profile_res.status_code, status.HTTP_200_OK)
        self.assertEqual(profile_res.data["full_name"], "Acme Hiring Lead")

        patch_res = self.client.patch(
            self.profile_url,
            {"full_name": "Updated Lead", "role": UserRole.ADMIN},
            format="json",
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data["full_name"], "Updated Lead")
        # Role must remain unchanged
        self.assertEqual(patch_res.data["role"], UserRole.EMPLOYER)

        # 4. Token refresh (with rotation enabled)
        refresh_res = self.client.post(
            self.refresh_url,
            {"refresh": refresh_token},
            format="json",
        )
        self.assertEqual(refresh_res.status_code, status.HTTP_200_OK)
        self.assertIn("access", refresh_res.data)
        latest_refresh = refresh_res.data.get("refresh", refresh_token)

        # 5. Logout blacklists the active refresh token
        logout_res = self.client.post(
            self.logout_url,
            {"refresh": latest_refresh},
            format="json",
        )
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

        # Blacklisted token can no longer be refreshed
        blacklisted_res = self.client.post(
            self.refresh_url,
            {"refresh": latest_refresh},
            format="json",
        )
        self.assertEqual(blacklisted_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_self_registration_rejects_privileged_roles(self):
        for role in (UserRole.ADMIN, UserRole.GOVERNMENT):
            res = self.client.post(
                self.register_url,
                {
                    "email": f"{role.lower()}@example.com",
                    "full_name": "Privileged Attempt",
                    "role": role,
                    "password": "StrongPassword123!",
                    "password_confirm": "StrongPassword123!",
                },
                format="json",
            )
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_profile_requires_authentication(self):
        res = self.client.get(self.profile_url)
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_openapi_schema_and_docs_endpoints(self):
        schema_res = self.client.get(reverse("schema"))
        self.assertEqual(schema_res.status_code, status.HTTP_200_OK)

        docs_res = self.client.get(reverse("swagger-ui"))
        self.assertEqual(docs_res.status_code, status.HTTP_200_OK)
