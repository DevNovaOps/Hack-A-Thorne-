"""Document management API views with strict ownership and private streaming."""

from django.db.models.deletion import ProtectedError
from django.http import FileResponse
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from common.responses import error_response, success_response
from common.throttling import UploadRateThrottle

from .models import Document
from .serializers import DocumentSerializer, DocumentUploadSerializer
from .storage import private_document_storage


def _get_owned_document(doc_id, user) -> Document:
    """Fetch document by UUID and enforce ownership."""
    try:
        doc = Document.objects.get(pk=doc_id)
    except (Document.DoesNotExist, ValueError) as exc:
        raise NotFound('Document not found.') from exc

    if doc.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this document.')
    return doc


class DocumentUploadView(APIView):
    """Upload and validate an identity document into private storage."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [UploadRateThrottle]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request):
        serializer = DocumentUploadSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        document = serializer.save()

        record_audit_event(
            AuditEventType.DOCUMENT_UPLOADED,
            user=request.user,
            request=request,
            entity_type='document',
            entity_id=str(document.id),
            metadata={
                'document_id': str(document.id),
                'document_type': document.document_type,
                'mime_type': document.mime_type,
                'file_size': document.file_size,
            },
        )

        return success_response(
            data={'document': DocumentSerializer(document).data},
            message='Document uploaded successfully',
            status_code=status.HTTP_201_CREATED,
        )


class DocumentListView(APIView):
    """List documents owned by the authenticated user."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = Document.objects.filter(user=request.user)
        doc_type = request.query_params.get('document_type')
        if doc_type:
            qs = qs.filter(document_type=doc_type.strip().upper())

        serializer = DocumentSerializer(qs, many=True)
        return success_response(
            data={'documents': serializer.data},
            message='Documents retrieved successfully',
        )


class DocumentDetailView(APIView):
    """Retrieve or delete a single owned document."""

    permission_classes = [IsAuthenticated]

    def get(self, request, doc_id):
        document = _get_owned_document(doc_id, request.user)
        return success_response(
            data={'document': DocumentSerializer(document).data},
            message='Document retrieved successfully',
        )

    def delete(self, request, doc_id):
        document = _get_owned_document(doc_id, request.user)
        doc_meta = {
            'document_id': str(document.id),
            'document_type': document.document_type,
            'file_size': document.file_size,
        }
        file_path = document.file_path

        try:
            document.delete()
        except ProtectedError:
            return error_response(
                message='Cannot delete a document referenced by an existing screening case.',
                errors={'document': 'referenced_by_screening'},
                status_code=status.HTTP_409_CONFLICT,
            )

        private_document_storage.delete_file(file_path)

        record_audit_event(
            AuditEventType.DOCUMENT_DELETED,
            user=request.user,
            request=request,
            entity_type='document',
            entity_id=doc_meta['document_id'],
            metadata=doc_meta,
        )

        return success_response(
            data={},
            message='Document deleted successfully',
        )


class DocumentContentView(APIView):
    """Stream private document file bytes only to the authenticated owner."""

    permission_classes = [IsAuthenticated]

    def get(self, request, doc_id):
        document = _get_owned_document(doc_id, request.user)
        try:
            file_handle = private_document_storage.open_file(document.file_path)
        except FileNotFoundError as exc:
            raise NotFound('Stored document file could not be located.') from exc

        response = FileResponse(file_handle, content_type=document.mime_type)
        response['Content-Disposition'] = f'inline; filename="{document.original_filename}"'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-store'
        return response
