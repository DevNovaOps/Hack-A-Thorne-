"""Document management API views with strict ownership and private streaming."""

import io

import cv2
import numpy as np
import pymupdf
from django.conf import settings
from django.db.models.deletion import ProtectedError
from django.http import FileResponse, HttpResponse
from PIL import Image, ImageOps, UnidentifiedImageError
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


class DocumentPagesMetaView(APIView):
    """Return page count and dimensions for a private document without modifying the original."""

    permission_classes = [IsAuthenticated]

    def get(self, request, doc_id):
        document = _get_owned_document(doc_id, request.user)
        try:
            with private_document_storage.open_file(document.file_path) as fh:
                raw_bytes = fh.read()
        except FileNotFoundError as exc:
            raise NotFound('Stored document file could not be located.') from exc

        pages = []
        if document.mime_type == 'application/pdf':
            try:
                with pymupdf.open(stream=raw_bytes, filetype='pdf') as pdf_doc:
                    for idx in range(pdf_doc.page_count):
                        rect = pdf_doc[idx].rect
                        w, h = float(rect.width), float(rect.height)
                        pages.append(
                            {
                                'page': idx + 1,
                                'width': round(w, 1),
                                'height': round(h, 1),
                                'orientation': 'landscape' if w > h else 'portrait',
                            }
                        )
            except Exception:
                return error_response(
                    message='Unable to inspect PDF page structure.',
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
        else:
            try:
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    oriented = ImageOps.exif_transpose(img)
                    w, h = int(oriented.width), int(oriented.height)
                    pages.append(
                        {
                            'page': 1,
                            'width': w,
                            'height': h,
                            'orientation': 'landscape' if w > h else 'portrait',
                        }
                    )
            except (UnidentifiedImageError, OSError):
                return error_response(
                    message='Unable to inspect image dimensions.',
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        return success_response(
            data={
                'document_id': str(document.id),
                'mime_type': document.mime_type,
                'page_count': len(pages),
                'pages': pages,
            },
            message='Document page metadata retrieved successfully',
        )


class DocumentPageImageView(APIView):
    """Render and stream a single private PDF/image page as PNG matched to the forensic coordinate frame."""

    permission_classes = [IsAuthenticated]

    def get(self, request, doc_id, page_num):
        document = _get_owned_document(doc_id, request.user)
        if page_num < 1:
            raise NotFound('Page number must be at least 1.')

        try:
            with private_document_storage.open_file(document.file_path) as fh:
                raw_bytes = fh.read()
        except FileNotFoundError as exc:
            raise NotFound('Stored document file could not be located.') from exc

        max_dim = int(getattr(settings, 'FORENSICS_MAX_IMAGE_DIM', 2200))
        if document.mime_type == 'application/pdf':
            try:
                with pymupdf.open(stream=raw_bytes, filetype='pdf') as pdf_doc:
                    total_pages = pdf_doc.page_count
                    if page_num > total_pages:
                        raise NotFound(f'Requested page {page_num} exceeds PDF page count ({total_pages}).')
                    # Match forensic pipeline dpi=180 + max_dim clamp for pixel-accurate overlay alignment
                    pix = pdf_doc[page_num - 1].get_pixmap(dpi=180, alpha=False)
                    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
            except NotFound:
                raise
            except Exception:
                return error_response(
                    message='Unable to render requested PDF page.',
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )
        else:
            if page_num != 1:
                raise NotFound('Image documents contain only 1 page.')
            try:
                with Image.open(io.BytesIO(raw_bytes)) as img:
                    oriented = ImageOps.exif_transpose(img).convert('RGB')
                    bgr = cv2.cvtColor(np.asarray(oriented), cv2.COLOR_RGB2BGR)
                    total_pages = 1
            except (UnidentifiedImageError, OSError):
                return error_response(
                    message='Unable to render image document.',
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                )

        h, w = bgr.shape[:2]
        if max(h, w) > max_dim:
            scale = float(max_dim) / float(max(h, w))
            bgr = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

        ok, encoded = cv2.imencode('.png', bgr)
        if not ok:
            return error_response(
                message='Failed to encode rendered page preview.',
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response = HttpResponse(encoded.tobytes(), content_type='image/png')
        response['Content-Disposition'] = f'inline; filename="page_{page_num}.png"'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-store'
        response['X-Page-Number'] = str(page_num)
        response['X-Page-Count'] = str(total_pages)
        return response
