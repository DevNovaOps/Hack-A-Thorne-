"""Authenticated, ownership-enforced REST API views for Watchlist management & screening cross-checks."""

import uuid

from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.screenings.models import Screening
from common.responses import success_response

from .models import WatchlistEntry, WatchlistMatch, WatchlistSeverity, WatchlistStatus
from .serializers import (
    WatchlistEntrySerializer,
    WatchlistEntryWriteSerializer,
    WatchlistMatchReviewSerializer,
    WatchlistMatchSerializer,
    WatchlistStatusSerializer,
)
from .services import check_screening_against_watchlist


def _get_owned_entry(identifier, user) -> WatchlistEntry:
    qs = WatchlistEntry.objects.select_related('created_by', 'updated_by')
    entry = None
    try:
        entry = qs.filter(pk=uuid.UUID(str(identifier))).first()
    except ValueError:
        entry = qs.filter(watchlist_id=str(identifier)).first()
    if entry is None:
        raise NotFound('Watchlist entry not found.')
    if entry.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this watchlist entry.')
    return entry


def _get_owned_screening(screening_id, user) -> Screening:
    try:
        screening = Screening.objects.select_related('document', 'user').get(pk=screening_id)
    except (Screening.DoesNotExist, ValueError) as exc:
        raise NotFound('Screening case not found.') from exc
    if screening.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this screening case.')
    return screening


class WatchlistListCreateView(APIView):
    """List/search/filter database-backed watchlist entries or create a new alert."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = WatchlistEntry.objects.filter(user=request.user).select_related('created_by', 'updated_by')

        q = (request.query_params.get('q') or '').strip()
        if q:
            qs = qs.filter(
                Q(watchlist_id__icontains=q)
                | Q(subject_name__icontains=q)
                | Q(document_number_masked__icontains=q)
                | Q(reason__icontains=q)
            )

        severity = (request.query_params.get('severity') or '').strip().upper()
        if severity and severity != 'ALL' and severity in WatchlistSeverity.values:
            qs = qs.filter(severity=severity)

        entry_status = (request.query_params.get('status') or '').strip().upper()
        if entry_status and entry_status != 'ALL' and entry_status in WatchlistStatus.values:
            qs = qs.filter(status=entry_status)

        try:
            page = max(1, int(request.query_params.get('page', 1)))
        except (TypeError, ValueError):
            page = 1
        try:
            page_size = min(100, max(1, int(request.query_params.get('page_size', 20))))
        except (TypeError, ValueError):
            page_size = 20

        total = qs.count()
        offset = (page - 1) * page_size
        items = list(qs[offset:offset + page_size])
        return success_response(
            data={
                'entries': WatchlistEntrySerializer(items, many=True).data,
                'pagination': {
                    'page': page,
                    'page_size': page_size,
                    'total': total,
                    'total_pages': max(1, (total + page_size - 1) // page_size),
                },
            },
            message='Watchlist entries retrieved successfully',
        )

    def post(self, request):
        serializer = WatchlistEntryWriteSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        entry = serializer.save()

        record_audit_event(
            AuditEventType.WATCHLIST_ENTRY_CREATED,
            user=request.user,
            entity_type='watchlist_entry',
            entity_id=str(entry.id),
            request=request,
            metadata={
                'watchlist_id': entry.watchlist_id,
                'severity': entry.severity,
                'status': entry.status,
                'document_number_masked': entry.document_number_masked,
            },
        )
        return success_response(
            data={'entry': WatchlistEntrySerializer(entry).data},
            message='Watchlist entry created successfully',
            status_code=status.HTTP_201_CREATED,
        )


class WatchlistDetailView(APIView):
    """Retrieve or update a single owned watchlist entry."""

    permission_classes = [IsAuthenticated]

    def get(self, request, entry_id):
        entry = _get_owned_entry(entry_id, request.user)
        return success_response(
            data={'entry': WatchlistEntrySerializer(entry).data},
            message='Watchlist entry retrieved successfully',
        )

    def patch(self, request, entry_id):
        entry = _get_owned_entry(entry_id, request.user)
        serializer = WatchlistEntryWriteSerializer(
            instance=entry,
            data=request.data,
            partial=True,
            context={'request': request},
        )
        serializer.is_valid(raise_exception=True)
        entry = serializer.save()

        record_audit_event(
            AuditEventType.WATCHLIST_ENTRY_UPDATED,
            user=request.user,
            entity_type='watchlist_entry',
            entity_id=str(entry.id),
            request=request,
            metadata={
                'watchlist_id': entry.watchlist_id,
                'severity': entry.severity,
                'status': entry.status,
            },
        )
        return success_response(
            data={'entry': WatchlistEntrySerializer(entry).data},
            message='Watchlist entry updated successfully',
        )


class WatchlistStatusUpdateView(APIView):
    """Activate, deactivate, or archive an owned watchlist entry."""

    permission_classes = [IsAuthenticated]

    def post(self, request, entry_id):
        entry = _get_owned_entry(entry_id, request.user)
        serializer = WatchlistStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        prev_status = entry.status
        entry.status = serializer.validated_data['status']
        entry.updated_by = request.user
        entry.save(update_fields=['status', 'updated_by', 'updated_at'])

        record_audit_event(
            AuditEventType.WATCHLIST_ENTRY_STATUS_CHANGED,
            user=request.user,
            entity_type='watchlist_entry',
            entity_id=str(entry.id),
            request=request,
            metadata={
                'watchlist_id': entry.watchlist_id,
                'previous_status': prev_status,
                'new_status': entry.status,
            },
        )
        return success_response(
            data={'entry': WatchlistEntrySerializer(entry).data},
            message='Watchlist entry status updated successfully',
        )


class ScreeningWatchlistCheckView(APIView):
    """Run or retrieve watchlist cross-check matches for an owned screening case."""

    permission_classes = [IsAuthenticated]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        qs = WatchlistMatch.objects.filter(screening=screening).select_related('watchlist_entry', 'reviewed_by')
        return success_response(
            data={'matches': WatchlistMatchSerializer(qs, many=True).data},
            message='Watchlist matches retrieved successfully',
        )

    def post(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        matches = check_screening_against_watchlist(
            screening=screening,
            user=request.user,
            request=request,
        )
        qs = WatchlistMatch.objects.filter(screening=screening).select_related('watchlist_entry', 'reviewed_by')
        return success_response(
            data={
                'matches': WatchlistMatchSerializer(qs, many=True).data,
                'checked_match_count': len(matches),
            },
            message='Watchlist cross-check completed',
        )


class WatchlistMatchReviewView(APIView):
    """Record officer disposition (confirmed/dismissed) on a potential watchlist match."""

    permission_classes = [IsAuthenticated]

    def post(self, request, match_id):
        try:
            match = WatchlistMatch.objects.select_related('watchlist_entry', 'reviewed_by').get(pk=match_id)
        except (WatchlistMatch.DoesNotExist, ValueError) as exc:
            raise NotFound('Watchlist match not found.') from exc
        if match.user_id != request.user.id:
            raise PermissionDenied('You do not have permission to review this watchlist match.')

        serializer = WatchlistMatchReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        match.review_status = serializer.validated_data['review_status']
        match.review_notes = serializer.validated_data['notes'].strip()
        match.reviewed_by = request.user
        match.reviewed_at = timezone.now()
        match.save(update_fields=['review_status', 'review_notes', 'reviewed_by', 'reviewed_at', 'updated_at'])

        record_audit_event(
            AuditEventType.WATCHLIST_MATCH_REVIEWED,
            user=request.user,
            entity_type='watchlist_match',
            entity_id=str(match.id),
            request=request,
            metadata={
                'screening_id': str(match.screening_id),
                'watchlist_id': match.watchlist_entry.watchlist_id,
                'review_status': match.review_status,
            },
        )
        return success_response(
            data={'match': WatchlistMatchSerializer(match).data},
            message='Watchlist match review recorded successfully',
        )
