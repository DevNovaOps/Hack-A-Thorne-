"""Document validation execution and result retrieval views."""

from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.documents.models import Document
from apps.validation.models import DocumentValidationResult
from apps.validation.services.engine import validate_document_ocr
from common.responses import success_response

from .serializers import DocumentValidationResultSerializer, summarize_validation_results


def _get_owned_document(document_id, user) -> Document:
    try:
        doc = Document.objects.get(pk=document_id)
    except (Document.DoesNotExist, ValueError) as exc:
        raise NotFound('Document not found.') from exc
    if doc.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this document.')
    return doc


class DocumentValidateView(APIView):
    """Run deterministic validation checks against the latest OCR result for a document."""

    permission_classes = [IsAuthenticated]

    def post(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        results = validate_document_ocr(document=document, user=request.user, request=request)
        return success_response(
            data={
                'results': DocumentValidationResultSerializer(results, many=True).data,
                'summary': summarize_validation_results(results),
            },
            message='Document validation completed successfully',
            status_code=status.HTTP_201_CREATED,
        )


class DocumentValidationResultsView(APIView):
    """Retrieve latest validation findings for an owned document."""

    permission_classes = [IsAuthenticated]

    def get(self, request, document_id):
        document = _get_owned_document(document_id, request.user)
        latest = (
            DocumentValidationResult.objects.filter(document=document)
            .order_by('-version')
            .values_list('version', flat=True)
            .first()
        )
        if latest is None:
            return success_response(
                data={'results': [], 'summary': summarize_validation_results([])},
                message='No validation results recorded yet',
            )

        rows = list(
            DocumentValidationResult.objects.filter(document=document, version=latest).order_by('created_at')
        )
        return success_response(
            data={
                'results': DocumentValidationResultSerializer(rows, many=True).data,
                'summary': summarize_validation_results(rows),
            },
            message='Document validation results retrieved successfully',
        )


class ValidationResultDetailView(APIView):
    """Retrieve a single validation finding by UUID (ownership enforced)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, result_id):
        try:
            row = DocumentValidationResult.objects.get(pk=result_id)
        except (DocumentValidationResult.DoesNotExist, ValueError) as exc:
            raise NotFound('Validation result not found.') from exc

        if row.user_id != request.user.id:
            raise PermissionDenied('You do not have permission to access this validation result.')

        return success_response(
            data={'result': DocumentValidationResultSerializer(row).data},
            message='Validation result retrieved successfully',
        )
