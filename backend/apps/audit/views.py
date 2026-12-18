"""Audit log read-only endpoints for the authenticated user."""

from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from common.responses import success_response

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AuditLog
        fields = ('id', 'event_type', 'entity_type', 'entity_id', 'ip_address', 'metadata', 'created_at')
        read_only_fields = fields


class MyAuditLogListView(APIView):
    """Return the authenticated user's recent security audit trail."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        logs = AuditLog.objects.filter(user=request.user)[:50]
        serializer = AuditLogSerializer(logs, many=True)
        return success_response(
            data={'logs': serializer.data},
            message='Audit logs retrieved successfully',
        )
