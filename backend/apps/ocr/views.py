"""OCR processing and result retrieval API views."""

from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.documents.models import Document
from apps.ocr.models import ExtractedField, OCRJob, OCRJobStatus, OCRResult
from apps.ocr.services.pipeline import process_document_ocr
from common.responses import error_response, success_response

from .serializers import (
    ExtractedFieldBulkUpdateSerializer,
    OCRJobSerializer,
    OCRResultSerializer,
)


def _get_owned_document(document_id, user) -> Document:
    try:
        doc = Document.objects.get(pk=document_id)
    except (Document.DoesNotExist, ValueError) as exc:
        raise NotFound('Document not found.') from exc
    if doc.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this document.')
    return doc


def _get_owned_job(job_id, user) -> OCRJob:
    try:
        job = OCRJob.objects.select_related('document').get(pk=job_id)
    except (OCRJob.DoesNotExist, ValueError) as exc:
        raise NotFound('OCR job not found.') from exc
    if job.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this OCR job.')
    return job


ALLOWED_OCR_LANGUAGES = {'auto', 'en', 'hi', 'gu', 'ar', 'fr', 'es', 'de', 'zh', 'ja', 'ru'}
ALLOWED_OCR_ENGINES = {'auto', 'legacy'}


class DocumentOCRProcessView(APIView):
    """Run real OCR extraction on an owned private document."""

    permission_classes = [IsAuthenticated]

    def post(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        raw_lang = (request.data.get('language') or request.query_params.get('language') or 'auto').strip().lower()
        language_hint = raw_lang if raw_lang in ALLOWED_OCR_LANGUAGES else 'auto'

        raw_eng = (request.data.get('engine') or request.query_params.get('engine') or 'auto').strip().lower()
        engine_pref = raw_eng if raw_eng in ALLOWED_OCR_ENGINES else 'auto'

        raw_tr = request.data.get('translate', request.query_params.get('translate', False))
        translate_req = str(raw_tr).lower() in {'1', 'true', 'yes'} if not isinstance(raw_tr, bool) else raw_tr

        job = process_document_ocr(
            document=document,
            user=request.user,
            request=request,
            language_hint=language_hint,
            engine_preference=engine_pref,
            translate=translate_req,
        )

        if job.status == OCRJobStatus.FAILED:
            return error_response(
                message=job.error_message or 'OCR processing failed.',
                errors={'job': OCRJobSerializer(job).data},
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            )

        result = OCRResult.objects.prefetch_related('fields').select_related('job').get(job=job)
        return success_response(
            data={
                'job': OCRJobSerializer(job).data,
                'result': OCRResultSerializer(result).data,
            },
            message='OCR extraction completed successfully',
            status_code=status.HTTP_201_CREATED,
        )


class DocumentOCRResultsView(APIView):
    """Retrieve the latest OCR result and processing job history for an owned document."""

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        jobs = OCRJob.objects.filter(document=document).order_by('-version')
        latest_result = (
            OCRResult.objects.filter(document=document)
            .prefetch_related('fields')
            .select_related('job')
            .order_by('-created_at')
            .first()
        )
        return success_response(
            data={
                'result': OCRResultSerializer(latest_result).data if latest_result else None,
                'jobs': OCRJobSerializer(jobs, many=True).data,
            },
            message='OCR results retrieved successfully',
        )


class DocumentOCRFieldsUpdateView(APIView):
    """Persist officer manual corrections to extracted OCR fields."""

    permission_classes = [IsAuthenticated]

    def patch(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        latest_result = (
            OCRResult.objects.filter(document=document)
            .prefetch_related('fields')
            .select_related('job')
            .order_by('-created_at')
            .first()
        )
        if not latest_result:
            raise NotFound('No OCR result found for this document.')

        serializer = ExtractedFieldBulkUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        existing = {f.field_name: f for f in latest_result.fields.all()}
        for item in serializer.validated_data['fields']:
            fname = item.get('field_name')
            if fname in existing and 'extracted_value' in item:
                field_obj = existing[fname]
                new_val = str(item['extracted_value'] or '').strip()
                if new_val != field_obj.extracted_value:
                    field_obj.extracted_value = new_val
                    field_obj.is_manually_edited = True
                    field_obj.save(update_fields=['extracted_value', 'is_manually_edited', 'updated_at'])

        latest_result.refresh_from_db()
        return success_response(
            data={'result': OCRResultSerializer(latest_result).data},
            message='Extracted fields updated successfully',
        )


class OCRJobDetailView(APIView):
    """Retrieve OCR job metadata by ID."""

    permission_classes = [IsAuthenticated]

    def get(self, request, job_id):
        job = _get_owned_job(job_id, request.user)
        return success_response(
            data={'job': OCRJobSerializer(job).data},
            message='OCR job retrieved successfully',
        )


class OCRJobResultsView(APIView):
    """Retrieve OCR result for a specific OCR job ID."""

    permission_classes = [IsAuthenticated]

    def get(self, request, job_id):
        job = _get_owned_job(job_id, request.user)
        result = OCRResult.objects.prefetch_related('fields').select_related('job').filter(job=job).first()
        return success_response(
            data={
                'job': OCRJobSerializer(job).data,
                'result': OCRResultSerializer(result).data if result else None,
            },
            message='OCR job results retrieved successfully',
        )
