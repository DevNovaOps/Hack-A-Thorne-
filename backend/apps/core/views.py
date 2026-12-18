"""Core health and system status views."""

from django.db import OperationalError, connections
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from common.responses import error_response, success_response


class HealthCheckView(APIView):
    """Verify API availability and MySQL database connectivity."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        db_status = 'connected'
        try:
            with connections['default'].cursor() as cursor:
                cursor.execute('SELECT 1')
                cursor.fetchone()
        except OperationalError:
            return error_response(
                message='Database connection failed.',
                errors={'database': 'unavailable'},
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return success_response(
            data={
                'status': 'ok',
                'service': 'verishield-backend',
                'database': db_status,
            },
            message='VeriShield AI API is healthy',
        )
