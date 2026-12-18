"""Screening and Case management API views."""

import uuid

from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from common.responses import success_response

from .models import Screening
from .serializers import (
    ScreeningCreateSerializer,
    ScreeningSerializer,
    ScreeningStatusUpdateSerializer,
)


def _get_owned_screening(identifier, user) -> Screening:
    """Resolve Screening by UUID or case_number and enforce user ownership."""
    qs = Screening.objects.select_related('document', 'user')
    screening = None
    try:
        parsed_uuid = uuid.UUID(str(identifier))
        screening = qs.filter(pk=parsed_uuid).first()
    except ValueError:
        screening = qs.filter(case_number=str(identifier)).first()

    if screening is None:
        raise NotFound('Screening case not found.')

    if screening.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this screening case.')
    return screening


class ScreeningListCreateView(APIView):
    """List user's screening cases or create a new case for an uploaded document."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Screening.objects.select_related('document', 'user').filter(user=request.user)
        status_filter = request.query_params.get('status')
        if status_filter:
            qs = qs.filter(screening_status=status_filter.strip().upper())

        serializer = ScreeningSerializer(qs, many=True)
        return success_response(
            data={'screenings': serializer.data},
            message='Screenings retrieved successfully',
        )

    def post(self, request):
        serializer = ScreeningCreateSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        screening = serializer.save()

        record_audit_event(
            AuditEventType.SCREENING_CREATED,
            user=request.user,
            request=request,
            entity_type='screening',
            entity_id=str(screening.id),
            metadata={
                'screening_id': str(screening.id),
                'case_number': screening.case_number,
                'document_id': str(screening.document_id),
                'screening_status': screening.screening_status,
            },
        )

        return success_response(
            data={'screening': ScreeningSerializer(screening).data},
            message='Screening case created successfully',
            status_code=status.HTTP_201_CREATED,
        )


class ScreeningDetailView(APIView):
    """Retrieve or update a single owned screening case."""

    permission_classes = [IsAuthenticated]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        return success_response(
            data={'screening': ScreeningSerializer(screening).data},
            message='Screening case retrieved successfully',
        )

    def patch(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        previous_status = screening.screening_status
        serializer = ScreeningStatusUpdateSerializer(instance=screening, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        screening = serializer.save()

        record_audit_event(
            AuditEventType.SCREENING_STATUS_UPDATED,
            user=request.user,
            request=request,
            entity_type='screening',
            entity_id=str(screening.id),
            metadata={
                'screening_id': str(screening.id),
                'case_number': screening.case_number,
                'previous_status': previous_status,
                'screening_status': screening.screening_status,
            },
        )

        return success_response(
            data={'screening': ScreeningSerializer(screening).data},
            message='Screening case updated successfully',
        )


class CaseListView(APIView):
    """List screening cases formatted for Case History and Dashboard views."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Screening.objects.select_related('document', 'user').filter(user=request.user)
        serializer = ScreeningSerializer(qs, many=True)
        return success_response(
            data={'cases': serializer.data},
            message='Cases retrieved successfully',
        )


class CaseDetailView(APIView):
    """Retrieve a single owned screening case by UUID or case_number."""

    permission_classes = [IsAuthenticated]

    def get(self, request, case_id):
        screening = _get_owned_screening(case_id, request.user)
        return success_response(
            data={'case': ScreeningSerializer(screening).data},
            message='Case retrieved successfully',
        )
