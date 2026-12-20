"""Screening and Case management API views."""

import uuid

from django.http import HttpResponse
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.reports.services.report_builder import build_screening_report
from apps.watchlist.models import WatchlistMatch
from apps.watchlist.serializers import WatchlistMatchSerializer
from common.responses import success_response

from .enrichment import build_screening_enrichments, load_screening_person_photo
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
        items = list(qs)
        enrichments = build_screening_enrichments(items)
        serializer = ScreeningSerializer(items, many=True, context={'enrichments': enrichments})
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
        enrichments = build_screening_enrichments([screening])
        return success_response(
            data={'screening': ScreeningSerializer(screening, context={'enrichments': enrichments}).data},
            message='Screening case created successfully',
            status_code=status.HTTP_201_CREATED,
        )


class ScreeningDetailView(APIView):
    """Retrieve or update a single owned screening case."""

    permission_classes = [IsAuthenticated]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        enrichments = build_screening_enrichments([screening])
        return success_response(
            data={'screening': ScreeningSerializer(screening, context={'enrichments': enrichments}).data},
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
        enrichments = build_screening_enrichments([screening])
        return success_response(
            data={'screening': ScreeningSerializer(screening, context={'enrichments': enrichments}).data},
            message='Screening case updated successfully',
        )


class ScreeningPersonPhotoView(APIView):
    """Stream the authenticated owner's screening person photo (selfie priority, then portrait crop)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        want_thumb = str(request.query_params.get('thumb', '1')).lower() not in ('0', 'false', 'no')
        loaded = load_screening_person_photo(screening, thumbnail=want_thumb)
        if loaded is None:
            raise NotFound('No selfie or detected document portrait is available for this screening.')
        raw_bytes, mime_type, source_label = loaded
        resp = HttpResponse(raw_bytes, content_type=mime_type)
        resp['Content-Length'] = str(len(raw_bytes))
        resp['Content-Disposition'] = 'inline; filename="screening-person.jpg"'
        resp['X-Photo-Source'] = source_label
        resp['X-Content-Type-Options'] = 'nosniff'
        resp['Cache-Control'] = 'private, no-store'
        resp['Access-Control-Expose-Headers'] = 'X-Photo-Source'
        return resp


class CaseListView(APIView):
    """List screening cases formatted for Cases, Screening History, and Dashboard views."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Screening.objects.select_related('document', 'user').filter(user=request.user)
        items = list(qs)
        enrichments = build_screening_enrichments(items)

        # Optional server-side filtering across real enriched attributes
        q = (request.query_params.get('q') or '').strip().lower()
        status_filter = (request.query_params.get('status') or '').strip().upper()
        risk_filter = (request.query_params.get('risk') or '').strip().upper()
        doc_filter = (request.query_params.get('document_type') or '').strip().upper()

        filtered: list[Screening] = []
        for s in items:
            en = enrichments.get(str(s.id), {})
            if status_filter and status_filter != 'ALL' and s.screening_status != status_filter:
                continue
            if risk_filter and risk_filter != 'ALL' and str(en.get('risk_classification', '')).upper() != risk_filter:
                continue
            if doc_filter and doc_filter != 'ALL' and str(en.get('effective_document_type', '')).upper() != doc_filter:
                continue
            if q:
                haystack = ' '.join([
                    s.case_number,
                    en.get('subject_name', ''),
                    en.get('masked_document_number', ''),
                    s.document.original_filename if s.document else '',
                ]).lower()
                if q not in haystack:
                    continue
            filtered.append(s)

        total = len(filtered)
        page_param = request.query_params.get('page')
        size_param = request.query_params.get('page_size')
        if page_param or size_param:
            try:
                page = max(1, int(page_param or 1))
            except (TypeError, ValueError):
                page = 1
            try:
                page_size = min(100, max(1, int(size_param or 10)))
            except (TypeError, ValueError):
                page_size = 10
            start = (page - 1) * page_size
            page_items = filtered[start:start + page_size]
            pagination = {
                'page': page,
                'page_size': page_size,
                'total': total,
                'total_pages': max(1, (total + page_size - 1) // page_size),
            }
        else:
            page_items = filtered
            pagination = {
                'page': 1,
                'page_size': max(1, total),
                'total': total,
                'total_pages': 1,
            }

        serializer = ScreeningSerializer(page_items, many=True, context={'enrichments': enrichments})
        return success_response(
            data={'cases': serializer.data, 'pagination': pagination},
            message='Cases retrieved successfully',
        )


class CaseDetailView(APIView):
    """Retrieve a single owned screening case by UUID or case_number with full persisted details."""

    permission_classes = [IsAuthenticated]

    def get(self, request, case_id):
        screening = _get_owned_screening(case_id, request.user)
        enrichments = build_screening_enrichments([screening])
        report = build_screening_report(screening)
        wl_matches = WatchlistMatch.objects.filter(screening=screening).select_related('watchlist_entry', 'reviewed_by')
        return success_response(
            data={
                'case': ScreeningSerializer(screening, context={'enrichments': enrichments}).data,
                'details': report,
                'watchlist_matches': WatchlistMatchSerializer(wl_matches, many=True).data,
            },
            message='Case retrieved successfully',
        )
