"""Root URL configuration for PS13 backend."""

from django.contrib import admin
from django.db import connection
from django.db.utils import OperationalError
from django.urls import include, path
from drf_spectacular.utils import extend_schema
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthCheckResponseSerializer(serializers.Serializer):
    """Schema for platform health check response."""

    status = serializers.CharField()
    database = serializers.CharField()


class HealthCheckView(APIView):
    """Verify API server and database connectivity."""

    permission_classes = [AllowAny]

    @extend_schema(
        tags=["System"],
        summary="Health check",
        responses={200: HealthCheckResponseSerializer, 503: HealthCheckResponseSerializer},
    )
    def get(self, request):
        try:
            connection.ensure_connection()
            db_status = "connected"
            http_status = status.HTTP_200_OK
        except OperationalError:
            db_status = "unavailable"
            http_status = status.HTTP_503_SERVICE_UNAVAILABLE

        return Response(
            {
                "status": "ok" if db_status == "connected" else "degraded",
                "database": db_status,
            },
            status=http_status,
        )


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health/", HealthCheckView.as_view(), name="health-check"),
    path("api/v1/auth/", include("apps.accounts.urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
