"""REST API views for forensic tampering detection with strict ownership & private evidence streaming."""

import pymupdf
from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.documents.models import Document
from apps.documents.storage import private_document_storage
from apps.forensics.models import (
    AIForensicAnalysis,
    AIForensicStatus,
    ForensicAnalysis,
    ForensicAnalysisStatus,
)
from apps.forensics.services.ai_engine import (
    get_ai_models_status,
    run_ai_forensic_analysis,
    run_ai_forensic_analysis_pages,
)
from apps.forensics.services.evidence import ALLOWED_EVIDENCE_KEYS, open_evidence_file
from apps.forensics.services.pipeline import run_forensic_analysis
from common.responses import error_response, success_response

from .serializers import (
    AIForensicAnalysisSerializer,
    ForensicAnalysisSerializer,
    ForensicAnalysisSummarySerializer,
    ForensicFindingSerializer,
)


def _get_document_page_count(document: Document) -> int:
    if document.mime_type != 'application/pdf':
        return 1
    try:
        with private_document_storage.open_file(document.file_path) as fh:
            raw = fh.read()
        with pymupdf.open(stream=raw, filetype='pdf') as pdf_doc:
            return max(1, pdf_doc.page_count)
    except Exception:
        return 1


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
    """Trigger forensic tampering analysis on an owned private document (or specific PDF page)."""

    permission_classes = [IsAuthenticated]

    def post(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        try:
            page_num = int(request.data.get('page', 1) or 1)
        except (TypeError, ValueError):
            return error_response(
                message='Page number must be a positive integer.',
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        page_count = _get_document_page_count(document)
        if page_num < 1 or page_num > page_count:
            return error_response(
                message=f'Requested page {page_num} is out of range (1–{page_count}).',
                status_code=status.HTTP_400_BAD_REQUEST,
            )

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
                'page_count': page_count,
                'analyzed_page': page_num,
            },
            message='Forensic analysis completed successfully',
            status_code=status.HTTP_201_CREATED,
        )


class DocumentForensicResultsView(APIView):
    """Retrieve latest forensic analysis (optionally filtered strictly by ?page=<n>) and version history."""

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        all_analyses = list(ForensicAnalysis.objects.filter(document=document).order_by('-version'))
        analyzed_pages = sorted(
            {
                int((a.summary or {}).get('analyzed_page') or 1)
                for a in all_analyses
                if a.status != ForensicAnalysisStatus.ANALYSIS_FAILED
            }
        )
        page_count = max(
            [_get_document_page_count(document)]
            + [int((a.summary or {}).get('page_count') or 1) for a in all_analyses]
        )

        raw_page = request.query_params.get('page')
        requested_page = None
        if raw_page is not None and str(raw_page).strip() != '':
            try:
                requested_page = int(raw_page)
            except (TypeError, ValueError):
                return error_response(
                    message='Query parameter "page" must be a positive integer.',
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            if requested_page < 1 or requested_page > page_count:
                return error_response(
                    message=f'Requested page {requested_page} is out of range (1–{page_count}).',
                    status_code=status.HTTP_400_BAD_REQUEST,
                )

        latest = None
        if requested_page is not None:
            # Strictly match the requested page so overlays from another page are NEVER returned
            match = next(
                (a for a in all_analyses if int((a.summary or {}).get('analyzed_page') or 1) == requested_page),
                None,
            )
            if match is not None:
                latest = ForensicAnalysis.objects.prefetch_related('findings').get(pk=match.pk)
        elif all_analyses:
            latest = ForensicAnalysis.objects.prefetch_related('findings').get(pk=all_analyses[0].pk)

        return success_response(
            data={
                'analysis': ForensicAnalysisSerializer(latest).data if latest else None,
                'findings': ForensicFindingSerializer(latest.findings.all(), many=True).data if latest else [],
                'summary': latest.summary if latest else None,
                'analyses': ForensicAnalysisSummarySerializer(all_analyses, many=True).data,
                'page_count': page_count,
                'analyzed_pages': analyzed_pages,
                'requested_page': requested_page,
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


def _get_owned_ai_analysis(analysis_id, user) -> AIForensicAnalysis:
    try:
        analysis = AIForensicAnalysis.objects.get(pk=analysis_id)
    except (AIForensicAnalysis.DoesNotExist, ValueError) as exc:
        raise NotFound('AI forensic analysis not found.') from exc
    if analysis.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this AI forensic analysis.')
    return analysis


class DocumentAIForensicAnalyzeView(APIView):
    """Run independent deep-learning forensic model inference on one or multiple PDF pages."""

    permission_classes = [IsAuthenticated]

    def post(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        page_count = _get_document_page_count(document)
        model_name = str(request.data.get('model') or 'trufor').strip().lower()

        raw_run_all = request.data.get('run_all', False)
        run_all = raw_run_all is True or str(raw_run_all).strip().lower() in {'true', '1', 'yes'}
        raw_pages = request.data.get('pages')

        try:
            active_page = int(request.data.get('page', 1) or 1)
        except (TypeError, ValueError):
            return error_response(
                message='Page number must be a positive integer.',
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        if active_page < 1 or active_page > page_count:
            return error_response(
                message=f'Requested page {active_page} is out of range (1–{page_count}).',
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        # Multi-page batch mode (`run_all: true` or explicit `pages: [1, 2]`)
        if run_all or raw_pages is not None:
            if run_all:
                target_pages = list(range(1, page_count + 1))
            else:
                if not isinstance(raw_pages, list) or not raw_pages:
                    return error_response(
                        message='"pages" must be a non-empty list of positive page numbers.',
                        status_code=status.HTTP_400_BAD_REQUEST,
                    )
                target_pages = []
                for item in raw_pages:
                    try:
                        pn = int(item)
                    except (TypeError, ValueError):
                        return error_response(
                            message=f'Invalid page number "{item}" in "pages".',
                            status_code=status.HTTP_400_BAD_REQUEST,
                        )
                    if pn < 1 or pn > page_count:
                        return error_response(
                            message=f'Requested page {pn} is out of range (1–{page_count}).',
                            status_code=status.HTTP_400_BAD_REQUEST,
                        )
                    if pn not in target_pages:
                        target_pages.append(pn)

            analyses = run_ai_forensic_analysis_pages(
                document=document,
                user=request.user,
                pages=target_pages,
                model_name=model_name,
                request=request,
            )
            serialized_list = [AIForensicAnalysisSerializer(a).data for a in analyses]
            completed_pages = sorted(
                {a.page_num for a in analyses if a.status == AIForensicStatus.COMPLETED}
            )
            failed_pages = [
                {'page': a.page_num, 'status': a.status, 'error': a.error_message}
                for a in analyses
                if a.status != AIForensicStatus.COMPLETED
            ]
            active_serialized = next(
                (s for s in serialized_list if s['page_num'] == active_page),
                serialized_list[0] if serialized_list else None,
            )

            all_unavailable = analyses and all(a.status == AIForensicStatus.MODEL_UNAVAILABLE for a in analyses)
            all_failed = analyses and not completed_pages
            if all_unavailable:
                return error_response(
                    message=analyses[0].error_message or 'Selected AI forensic model is unavailable.',
                    errors={'analysis': active_serialized, 'analyses': serialized_list, 'failed_pages': failed_pages},
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                )
            if all_failed:
                return error_response(
                    message=analyses[0].error_message or 'AI forensic analysis failed on all requested pages.',
                    errors={'analysis': active_serialized, 'analyses': serialized_list, 'failed_pages': failed_pages},
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

            return success_response(
                data={
                    'analysis': active_serialized,
                    'analyses': serialized_list,
                    'page_count': page_count,
                    'analyzed_page': active_serialized['page_num'] if active_serialized else active_page,
                    'analyzed_pages': completed_pages,
                    'requested_pages': target_pages,
                    'failed_pages': failed_pages,
                },
                message=(
                    f'AI forensic analysis completed on {len(completed_pages)} of {len(target_pages)} page(s)'
                ),
                status_code=status.HTTP_201_CREATED,
            )

        # Single-page backward-compatible mode
        analysis = run_ai_forensic_analysis(
            document=document,
            user=request.user,
            page_num=active_page,
            model_name=model_name,
            request=request,
        )
        serialized = AIForensicAnalysisSerializer(analysis).data

        if analysis.status == AIForensicStatus.MODEL_UNAVAILABLE:
            return error_response(
                message=analysis.error_message or 'Selected AI forensic model is unavailable.',
                errors={'analysis': serialized},
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if analysis.status in {AIForensicStatus.UNSUPPORTED_FORMAT, AIForensicStatus.ANALYSIS_FAILED}:
            return error_response(
                message=analysis.error_message or 'AI forensic analysis failed.',
                errors={'analysis': serialized},
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        return success_response(
            data={
                'analysis': serialized,
                'page_count': page_count,
                'analyzed_page': active_page,
            },
            message='AI forensic analysis completed successfully',
            status_code=status.HTTP_201_CREATED,
        )


class DocumentAIForensicResultsView(APIView):
    """Retrieve persisted AI forensic results (strictly filtered by ?page= and optional ?model=)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        page_count = _get_document_page_count(document)
        qs = AIForensicAnalysis.objects.filter(document=document).order_by('-created_at')

        model_filter = (request.query_params.get('model') or '').strip().lower()
        if model_filter:
            qs = qs.filter(model_name=model_filter)

        all_analyses = list(qs)
        analyzed_pages = sorted(
            {a.page_num for a in all_analyses if a.status == AIForensicStatus.COMPLETED}
        )

        raw_page = request.query_params.get('page')
        requested_page = None
        if raw_page is not None and str(raw_page).strip() != '':
            try:
                requested_page = int(raw_page)
            except (TypeError, ValueError):
                return error_response(
                    message='Query parameter "page" must be a positive integer.',
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            if requested_page < 1 or requested_page > page_count:
                return error_response(
                    message=f'Requested page {requested_page} is out of range (1–{page_count}).',
                    status_code=status.HTTP_400_BAD_REQUEST,
                )

        latest = None
        if requested_page is not None:
            latest = next((a for a in all_analyses if a.page_num == requested_page), None)
        elif all_analyses:
            latest = all_analyses[0]

        models_status = get_ai_models_status()
        return success_response(
            data={
                'analysis': AIForensicAnalysisSerializer(latest).data if latest else None,
                'analyses': AIForensicAnalysisSerializer(all_analyses[:20], many=True).data,
                'page_count': page_count,
                'analyzed_pages': analyzed_pages,
                'requested_page': requested_page,
                'models': models_status['models'],
                'device_info': models_status['device_info'],
            },
            message='AI forensic results retrieved successfully',
        )


class AIForensicAnalysisDetailView(APIView):
    """Retrieve a single AI forensic analysis record by UUID (ownership enforced)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, analysis_id):
        analysis = _get_owned_ai_analysis(analysis_id, request.user)
        return success_response(
            data={'analysis': AIForensicAnalysisSerializer(analysis).data},
            message='AI forensic analysis retrieved successfully',
        )


class AIForensicEvidenceContentView(APIView):
    """Stream private AI localization or reliability map PNG strictly to the authenticated owner."""

    permission_classes = [IsAuthenticated]

    def get(self, request, analysis_id):
        analysis = _get_owned_ai_analysis(analysis_id, request.user)
        kind = (request.query_params.get('kind') or 'localization').strip().lower()
        if kind == 'localization':
            rel_path = analysis.localization_artifact_path
            filename = 'ai_localization_heatmap.png'
        elif kind == 'reliability':
            rel_path = analysis.reliability_artifact_path
            filename = 'ai_reliability_map.png'
        else:
            raise NotFound('Requested AI evidence kind is not valid (use "localization" or "reliability").')

        if not rel_path:
            raise NotFound(f'AI {kind} evidence artifact is not available for this analysis.')
        try:
            fh = open_evidence_file(rel_path)
        except FileNotFoundError as exc:
            raise NotFound('Stored AI evidence image could not be located.') from exc

        response = FileResponse(fh, content_type='image/png')
        response['Content-Disposition'] = f'inline; filename="{filename}"'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-store'
        return response
