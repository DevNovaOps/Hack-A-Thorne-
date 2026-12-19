"""REST API views for forensic tampering detection with strict ownership & private evidence streaming."""

from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.documents.models import Document
from apps.forensics.models import ForensicAnalysis, ForensicAnalysisStatus
from apps.forensics.services.evidence import ALLOWED_EVIDENCE_KEYS, open_evidence_file
from apps.forensics.services.pipeline import run_forensic_analysis
from common.responses import error_response, success_response

from .serializers import (
    ForensicAnalysisSerializer,
    ForensicAnalysisSummarySerializer,
    ForensicFindingSerializer,
)


def _get_owned_document(document_id, user) -> Document:
    try:
        doc = Document.objects.get(pk=document_id)
    except (Document.DoesNotExist, ValueError) as exc:
        raise NotFound('Document not found.') from exc
    if doc.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this document.')
    return doc


def _get_owned_analysis(analysis_id, user) -> ForensicAnalysis:
    try:
        analysis = ForensicAnalysis.objects.prefetch_related('findings').get(pk=analysis_id)
    except (ForensicAnalysis.DoesNotExist, ValueError) as exc:
        raise NotFound('Forensic analysis not found.') from exc
    if analysis.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this forensic analysis.')
    return analysis


class DocumentForensicAnalyzeView(APIView):
    """Trigger forensic tampering analysis on an owned private document."""

    permission_classes = [IsAuthenticated]

    def post(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        try:
            page_num = max(1, int(request.data.get('page', 1) or 1))
        except (TypeError, ValueError):
            page_num = 1

        analysis = run_forensic_analysis(
            document=document,
            user=request.user,
            page_num=page_num,
            request=request,
        )

        if analysis.status == ForensicAnalysisStatus.ANALYSIS_FAILED:
            return error_response(
                message=analysis.error_message or 'Forensic analysis failed.',
                errors={'analysis': ForensicAnalysisSummarySerializer(analysis).data},
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        analysis = ForensicAnalysis.objects.prefetch_related('findings').get(pk=analysis.pk)
        return success_response(
            data={
                'analysis': ForensicAnalysisSerializer(analysis).data,
                'findings': ForensicFindingSerializer(analysis.findings.all(), many=True).data,
                'summary': analysis.summary,
            },
            message='Forensic analysis completed successfully',
            status_code=status.HTTP_201_CREATED,
        )


class DocumentForensicResultsView(APIView):
    """Retrieve latest forensic analysis, findings, and version history for an owned document."""

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        analyses = ForensicAnalysis.objects.filter(document=document).order_by('-version')
        latest = (
            ForensicAnalysis.objects.filter(document=document)
            .prefetch_related('findings')
            .order_by('-version')
            .first()
        )
        return success_response(
            data={
                'analysis': ForensicAnalysisSerializer(latest).data if latest else None,
                'findings': ForensicFindingSerializer(latest.findings.all(), many=True).data if latest else [],
                'summary': latest.summary if latest else None,
                'analyses': ForensicAnalysisSummarySerializer(analyses, many=True).data,
            },
            message='Forensic results retrieved successfully',
        )


class ForensicAnalysisDetailView(APIView):
    """Retrieve a single forensic analysis by UUID (ownership enforced)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, analysis_id):
        analysis = _get_owned_analysis(analysis_id, request.user)
        return success_response(
            data={'analysis': ForensicAnalysisSerializer(analysis).data},
            message='Forensic analysis retrieved successfully',
        )


class ForensicAnalysisFindingsView(APIView):
    """Retrieve all findings for a specific forensic analysis (ownership enforced)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, analysis_id):
        analysis = _get_owned_analysis(analysis_id, request.user)
        return success_response(
            data={
                'analysis_id': str(analysis.id),
                'status': analysis.status,
                'findings': ForensicFindingSerializer(analysis.findings.all(), many=True).data,
                'summary': analysis.summary,
            },
            message='Forensic findings retrieved successfully',
        )


class ForensicEvidenceContentView(APIView):
    """Stream private generated forensic evidence PNG only to the authenticated owner."""

    permission_classes = [IsAuthenticated]

    def get(self, request, analysis_id, evidence_key):
        if evidence_key not in ALLOWED_EVIDENCE_KEYS:
            raise NotFound('Requested evidence artifact is not valid.')
        analysis = _get_owned_analysis(analysis_id, request.user)
        rel_path = (analysis.evidence_paths or {}).get(evidence_key)
        if not rel_path:
            raise NotFound('Evidence artifact not available for this analysis.')
        try:
            fh = open_evidence_file(rel_path)
        except FileNotFoundError as exc:
            raise NotFound('Stored evidence image could not be located.') from exc

        response = FileResponse(fh, content_type='image/png')
        response['Content-Disposition'] = f'inline; filename="{evidence_key}.png"'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-store'
        return response
