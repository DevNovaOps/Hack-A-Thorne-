"""Comprehensive API tests for registration, JWT auth, profile, password flows, and audit logs."""

import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from rest_framework import status
from rest_framework.test import APITestCase

from apps.audit.models import AuditEventType, AuditLog

User = get_user_model()


class AuthenticationAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.register_url = '/api/auth/register/'
        self.login_url = '/api/auth/login/'
        self.logout_url = '/api/auth/logout/'
        self.refresh_url = '/api/auth/token/refresh/'
        self.me_url = '/api/auth/me/'
        self.change_password_url = '/api/auth/change-password/'
        self.forgot_password_url = '/api/auth/forgot-password/'
        self.reset_password_url = '/api/auth/reset-password/'
        self.audit_logs_url = '/api/audit/logs/'

        self.valid_payload = {
            'full_name': 'Officer Maya Lin',
            'email': 'maya.lin@verishield.gov',
            'password': 'StrongPassword#2026',
            'confirm_password': 'StrongPassword#2026',
        }

    def _register_and_login_user(self):
        res = self.client.post(self.register_url, self.valid_payload, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        return res.data['data']

    def test_register_success_and_audit_log(self):
        response = self.client.post(self.register_url, self.valid_payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(response.data['success'])
        data = response.data['data']
        self.assertIn('access', data)
        self.assertIn('refresh', data)
        self.assertEqual(data['user']['email'], 'maya.lin@verishield.gov')
        self.assertEqual(data['user']['full_name'], 'Officer Maya Lin')
        self.assertNotIn('password', data['user'])
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.USER_REGISTERED).exists())

    def test_register_duplicate_email_rejected(self):
        self.client.post(self.register_url, self.valid_payload, format='json')
        dup_payload = {**self.valid_payload, 'email': 'MAYA.LIN@verishield.gov'}
        response = self.client.post(self.register_url, dup_payload, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(response.data['success'])

    def test_register_password_validation(self):
        weak = {**self.valid_payload, 'password': '123', 'confirm_password': '123'}
        res_weak = self.client.post(self.register_url, weak, format='json')
        self.assertEqual(res_weak.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res_weak.data['success'])

        no_upper_special = {
            **self.valid_payload,
            'password': 'lowercase12345',
            'confirm_password': 'lowercase12345',
        }
        res_complexity = self.client.post(self.register_url, no_upper_special, format='json')
        self.assertEqual(res_complexity.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res_complexity.data['success'])

        mismatch = {**self.valid_payload, 'confirm_password': 'DifferentPassword#2026'}
        res_mismatch = self.client.post(self.register_url, mismatch, format='json')
        self.assertEqual(res_mismatch.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res_mismatch.data['success'])

    def test_login_success_and_invalid_credentials(self):
        self._register_and_login_user()

        bad = self.client.post(
            self.login_url,
            {'email': 'maya.lin@verishield.gov', 'password': 'WrongPassword!'},
            format='json',
        )
        self.assertEqual(bad.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(bad.data['success'])
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.LOGIN_FAILED).exists())

        good = self.client.post(
            self.login_url,
            {'email': 'maya.lin@verishield.gov', 'password': 'StrongPassword#2026'},
            format='json',
        )
        self.assertEqual(good.status_code, status.HTTP_200_OK)
        self.assertTrue(good.data['success'])
        self.assertIn('access', good.data['data'])
        self.assertIn('refresh', good.data['data'])
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.LOGIN_SUCCESS).exists())

    def test_token_refresh_and_logout_blacklisting(self):
        auth_data = self._register_and_login_user()
        refresh_token = auth_data['refresh']

        refreshed = self.client.post(self.refresh_url, {'refresh': refresh_token}, format='json')
        self.assertEqual(refreshed.status_code, status.HTTP_200_OK)
        self.assertTrue(refreshed.data['success'])
        new_access = refreshed.data['data']['access']
        new_refresh = refreshed.data['data'].get('refresh', refresh_token)

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {new_access}')
        logout_res = self.client.post(self.logout_url, {'refresh': new_refresh}, format='json')
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.LOGOUT).exists())

        # Blacklisted refresh token must be rejected
        reuse_res = self.client.post(self.refresh_url, {'refresh': new_refresh}, format='json')
        self.assertEqual(reuse_res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(reuse_res.data['success'])

    def test_protected_endpoint_and_profile_update(self):
        unauth_res = self.client.get(self.me_url)
        self.assertEqual(unauth_res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(unauth_res.data['success'])

        auth_data = self._register_and_login_user()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_data["access"]}')

        me_res = self.client.get(self.me_url)
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data['data']['user']['email'], 'maya.lin@verishield.gov')

        patch_res = self.client.patch(
            self.me_url,
            {'full_name': 'Officer Maya Lin-Tan', 'checkpoint': 'Terminal 1 — VIP Arrivals'},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['data']['user']['full_name'], 'Officer Maya Lin-Tan')
        self.assertEqual(patch_res.data['data']['user']['checkpoint'], 'Terminal 1 — VIP Arrivals')
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.PROFILE_UPDATED).exists())

    def test_change_password_flow(self):
        auth_data = self._register_and_login_user()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_data["access"]}')

        wrong_curr = self.client.post(
            self.change_password_url,
            {
                'current_password': 'WrongPassword#123',
                'new_password': 'NewStrongPassword#2026',
                'confirm_password': 'NewStrongPassword#2026',
            },
            format='json',
        )
        self.assertEqual(wrong_curr.status_code, status.HTTP_400_BAD_REQUEST)

        ok_res = self.client.post(
            self.change_password_url,
            {
                'current_password': 'StrongPassword#2026',
                'new_password': 'NewStrongPassword#2026',
                'confirm_password': 'NewStrongPassword#2026',
            },
            format='json',
        )
        self.assertEqual(ok_res.status_code, status.HTTP_200_OK)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.PASSWORD_CHANGED).exists())

        self.client.credentials()
        login_res = self.client.post(
            self.login_url,
            {'email': 'maya.lin@verishield.gov', 'password': 'NewStrongPassword#2026'},
            format='json',
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)

    def test_forgot_and_reset_password_flow(self):
        self._register_and_login_user()
        mail.outbox.clear()

        forgot_res = self.client.post(
            self.forgot_password_url,
            {'email': 'maya.lin@verishield.gov'},
            format='json',
        )
        self.assertEqual(forgot_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.PASSWORD_RESET_REQUESTED).exists())

        match = re.search(r'uid=([^&\s]+)&token=([^\s]+)', mail.outbox[0].body)
        self.assertIsNotNone(match)
        uid, token = match.group(1), match.group(2)

        reset_res = self.client.post(
            self.reset_password_url,
            {
                'uid': uid,
                'token': token,
                'new_password': 'ResetPassword#2026',
                'confirm_password': 'ResetPassword#2026',
            },
            format='json',
        )
        self.assertEqual(reset_res.status_code, status.HTTP_200_OK)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.PASSWORD_RESET_COMPLETED).exists())

        # Token cannot be reused after password reset
        reuse_res = self.client.post(
            self.reset_password_url,
            {
                'uid': uid,
                'token': token,
                'new_password': 'AnotherPassword#2026',
                'confirm_password': 'AnotherPassword#2026',
            },
            format='json',
        )
        self.assertEqual(reuse_res.status_code, status.HTTP_400_BAD_REQUEST)

        # New password works for login
        login_res = self.client.post(
            self.login_url,
            {'email': 'maya.lin@verishield.gov', 'password': 'ResetPassword#2026'},
            format='json',
        )
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)

    def test_audit_logs_endpoint_never_leaks_secrets(self):
        auth_data = self._register_and_login_user()
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {auth_data["access"]}')

        logs_res = self.client.get(self.audit_logs_url)
        self.assertEqual(logs_res.status_code, status.HTTP_200_OK)
        serialized = str(logs_res.data)
        self.assertNotIn('StrongPassword#2026', serialized)
        self.assertNotIn(auth_data['access'], serialized)
        self.assertNotIn(auth_data['refresh'], serialized)
