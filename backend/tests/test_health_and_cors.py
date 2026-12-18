"""Tests for core health endpoint, database connectivity, and CORS headers."""

from django.db import connection
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase


class HealthAndCorsTests(APITestCase):
    def test_database_connectivity(self):
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            row = cursor.fetchone()
        self.assertEqual(row[0], 1)

    def test_health_endpoint_returns_ok(self):
        response = self.client.get('/api/core/health/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertTrue(response.data['success'])
        self.assertEqual(response.data['data']['status'], 'ok')
        self.assertEqual(response.data['data']['database'], 'connected')

    @override_settings(
        CORS_ALLOWED_ORIGINS=['http://localhost:5173'],
        CORS_ALLOW_CREDENTIALS=True,
    )
    def test_cors_allows_configured_frontend_origin(self):
        response = self.client.get(
            '/api/core/health/',
            HTTP_ORIGIN='http://localhost:5173',
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response.headers.get('Access-Control-Allow-Origin'),
            'http://localhost:5173',
        )
        self.assertEqual(
            response.headers.get('Access-Control-Allow-Credentials'),
            'true',
        )

    @override_settings(
        CORS_ALLOWED_ORIGINS=['http://localhost:5173'],
        CORS_ALLOW_CREDENTIALS=True,
    )
    def test_cors_rejects_untrusted_origin(self):
        response = self.client.get(
            '/api/core/health/',
            HTTP_ORIGIN='https://evil.example.com',
        )
        self.assertNotIn('Access-Control-Allow-Origin', response.headers)
