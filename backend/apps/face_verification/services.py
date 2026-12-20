"""Orchestration service connecting private Django storage to the independent ai/face_verification engine.

Biometric privacy safeguards:
  - Explicit consent required before processing any selfie.
  - Raw facial embeddings NEVER touch the database, logs, or API responses.
  - Short-lived private selfie files live under PRIVATE_MEDIA_ROOT/face_verification/<id>/
    and are never exposed via public URLs.
  - PDFs are rendered per page using the exact Phase 4 dpi=180 coordinate frame.
"""

from __future__ import annotations

import io
import sys
import uuid
from datetime import timedelta
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.documents.models import Document
from apps.documents.storage import private_document_storage
from apps.forensics.models import ForensicAnalysis, ForensicDetectionType
from apps.screenings.models import Screening

from .models import FaceVerification, FaceVerificationStatus, LivenessStatus

REPO_ROOT = Path(settings.BASE_DIR).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

ALLOWED_SELFIE_MIME_TYPES = {'image/jpeg', 'image/png', 'image/webp'}
MAX_SELFIE_BYTES = int(getattr(settings, 'MAX_SELFIE_UPLOAD_SIZE', 5 * 1024 * 1024))


def _private_root() -> Path:
    root = Path(settings.PRIVATE_MEDIA_ROOT).resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _safe_resolve(rel_path: str) -> Path:
    norm = str(rel_path or '').lstrip('/\\')
    root = _private_root()
    candidate = (root / norm).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValidationError('Invalid private selfie path.') from exc
    return candidate


def _save_private_selfie(verification_id: uuid.UUID, raw_bytes: bytes, ext: str) -> str:
    rel_path = Path('face_verification') / str(verification_id) / f'selfie.{ext}'
    full = _safe_resolve(str(rel_path))
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_bytes(raw_bytes)
    return str(rel_path).replace('\\', '/')


def open_private_selfie(rel_path: str):
    full = _safe_resolve(rel_path)
    if not full.is_file():
        raise FileNotFoundError('Stored selfie artifact not found.')
    return open(full, 'rb')


def purge_expired_selfies(retention_hours: int | None = None) -> int:
    """Retention helper: delete stored selfie image files older than configured retention window."""
    hours = int(retention_hours if retention_hours is not None else getattr(settings, 'FACE_SELFIE_RETENTION_HOURS', 24))
    cutoff = timezone.now() - timedelta(hours=max(1, hours))
    deleted = 0
    for rec in FaceVerification.objects.filter(created_at__lt=cutoff).exclude(selfie_storage_path=''):
        try:
            p = _safe_resolve(rec.selfie_storage_path)
            if p.is_file():
                p.unlink()
        except (OSError, ValidationError):
            pass
        rec.selfie_storage_path = ''
        rec.save(update_fields=['selfie_storage_path', 'updated_at'])
        deleted += 1
    return deleted


def validate_selfie_upload(uploaded_file) -> tuple[bytes, str, str]:
    """Validate uploaded selfie MIME, size, and real image signature via Pillow."""
    if uploaded_file is None:
        raise ValueError('Selfie image file is required.')
    if uploaded_file.size <= 0:
        raise ValueError('Uploaded selfie file is empty.')
    if uploaded_file.size > MAX_SELFIE_BYTES:
        raise ValueError(f'Selfie file exceeds maximum allowed size ({MAX_SELFIE_BYTES // (1024 * 1024)} MB).')

    raw = uploaded_file.read()
    try:
        with Image.open(io.BytesIO(raw)) as img:
            fmt = (img.format or '').upper()
            img.verify()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError('Uploaded selfie is not a valid image file.') from exc

    ext_map = {'JPEG': ('jpg', 'image/jpeg'), 'JPG': ('jpg', 'image/jpeg'), 'PNG': ('png', 'image/png'), 'WEBP': ('webp', 'image/webp')}
    if fmt not in ext_map:
        raise ValueError(f'Unsupported selfie image format: {fmt or "UNKNOWN"}. Allowed: JPEG, PNG, WEBP.')
    ext, mime = ext_map[fmt]
    return raw, ext, mime


def _render_document_bytes_for_page(document: Document, page_num: int) -> bytes:
    """Read authorized private document bytes; render target PDF page to PNG at dpi=180 without mutating original."""
    with private_document_storage.open_file(document.file_path) as fh:
        raw = fh.read()
    if document.mime_type != 'application/pdf':
        if page_num != 1:
            raise ValueError('Image documents contain only 1 page.')
        with Image.open(io.BytesIO(raw)) as img:
            oriented = ImageOps.exif_transpose(img).convert('RGB')
            out = io.BytesIO()
            oriented.save(out, format='PNG')
            return out.getvalue()

    # Preserve native dpi=180 scan detail for small passport portraits (never JPEG-recompress)
    max_dim = max(2400, int(getattr(settings, 'FORENSICS_MAX_IMAGE_DIM', 2200)))
    with pymupdf.open(stream=raw, filetype='pdf') as pdf_doc:
        if page_num < 1 or page_num > pdf_doc.page_count:
            raise ValueError(f'Requested page {page_num} is out of range (1–{pdf_doc.page_count}).')
        pix = pdf_doc[page_num - 1].get_pixmap(dpi=180, alpha=False)
        arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    h, w = bgr.shape[:2]
    if max(h, w) > max_dim:
        scale = float(max_dim) / float(max(h, w))
        bgr = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    ok, encoded = cv2.imencode('.png', bgr)
    if not ok:
        raise RuntimeError('Failed to render PDF page for face verification.')
    return encoded.tobytes()


def _get_phase4_portrait_hint(document: Document, page_num: int) -> dict | None:
    """Reuse Phase 4 portrait bounding box on the exact same page when available."""
    for fa in ForensicAnalysis.objects.filter(document=document).prefetch_related('findings').order_by('-version'):
        if int((fa.summary or {}).get('analyzed_page') or 1) == int(page_num):
            f = next((x for x in fa.findings.all() if x.detection_type == ForensicDetectionType.PORTRAIT and x.bounding_box), None)
            if f:
                return f.bounding_box
            break
    return None


def get_face_models_status() -> dict:
    from ai.face_verification import get_face_pipeline
    return get_face_pipeline().get_status()


def run_face_verification(
    *,
    screening: Screening,
    user,
    selfie_bytes: bytes,
    selfie_ext: str,
    consent_given: bool,
    capture_source: str = 'upload',
    page_num: int = 1,
    request=None,
) -> FaceVerification:
    """Execute privacy-conscious 1:1 face verification and persist result without raw embeddings."""
    from ai.face_verification import (
        FaceInvalidInputError,
        FaceModelUnavailableError,
        MultipleFacesError,
        get_face_pipeline,
    )

    document = screening.document
    src = 'camera' if str(capture_source).strip().lower() == 'camera' else 'upload'
    now = timezone.now()

    with transaction.atomic():
        Screening.objects.select_for_update().get(pk=screening.pk)
        last_ver = (
            FaceVerification.objects.filter(screening=screening).aggregate(m=models.Max('version'))['m'] or 0
        )
        verification = FaceVerification.objects.create(
            screening=screening,
            document=document,
            user=user,
            version=last_ver + 1,
            source_page=page_num,
            capture_source=src,
            consent_given=bool(consent_given),
            consent_timestamp=now if consent_given else None,
            verification_status=FaceVerificationStatus.PROCESSING_FAILED,
            liveness_status=LivenessStatus.LIVENESS_NOT_VERIFIED,
            manual_review_required=True,
        )

    record_audit_event(
        AuditEventType.FACE_VERIFICATION_STARTED,
        user=user,
        entity_type='face_verification',
        entity_id=str(verification.id),
        request=request,
        metadata={
            'screening_id': str(screening.id),
            'document_id': str(document.id),
            'page_num': page_num,
            'capture_source': src,
            'consent_given': bool(consent_given),
            'version': verification.version,
        },
    )

    try:
        doc_bytes = _render_document_bytes_for_page(document, page_num)
        hint = _get_phase4_portrait_hint(document, page_num)
        pipeline = get_face_pipeline()
        result = pipeline.verify_bytes(
            doc_bytes,
            selfie_bytes,
            portrait_box_hint=hint,
            capture_source=src,
        )

        # Persist short-lived selfie privately strictly when enabled
        store_selfies = bool(getattr(settings, 'FACE_STORE_SELFIE_ARTIFACTS', True))
        selfie_path = _save_private_selfie(verification.id, selfie_bytes, selfie_ext) if store_selfies else ''

        liveness_data = result.get('liveness') or {}
        verification.selfie_storage_path = selfie_path
        verification.verification_status = result['verification_status']
        verification.model_name = result.get('model_name') or ''
        verification.model_version = result.get('model_version') or ''
        verification.detector_model = result.get('detector_model') or ''
        verification.similarity_metric = result.get('similarity_metric') or 'cosine'
        verification.similarity_score = result.get('similarity_score')
        verification.threshold_version = result.get('threshold_version') or ''
        verification.threshold_calibrated = bool(result.get('threshold_calibrated', False))
        verification.document_face = result.get('document_face') or {}
        verification.selfie_face = result.get('selfie_face') or {}
        verification.document_quality = result.get('document_quality') or {}
        verification.selfie_quality = result.get('selfie_quality') or {}
        verification.liveness_status = liveness_data.get('status') or LivenessStatus.LIVENESS_NOT_VERIFIED
        verification.liveness_details = liveness_data
        verification.stages = result.get('stages') or []
        verification.explanation = result.get('explanation') or ''
        verification.probability_disclaimer = result.get('probability_disclaimer') or ''
        verification.processing_time_ms = result.get('processing_time_ms')
        verification.manual_review_required = bool(result.get('manual_review_required', True))
        verification.save()

        record_audit_event(
            AuditEventType.FACE_VERIFICATION_COMPLETED,
            user=user,
            entity_type='face_verification',
            entity_id=str(verification.id),
            request=request,
            metadata={
                'screening_id': str(screening.id),
                'verification_status': verification.verification_status,
                'liveness_status': verification.liveness_status,
                'threshold_version': verification.threshold_version,
                'processing_time_ms': verification.processing_time_ms,
                # ZERO biometric vectors or image contents in logs!
            },
        )
        return verification

    except (MultipleFacesError, FaceInvalidInputError, ValueError) as exc:
        verification.verification_status = FaceVerificationStatus.PROCESSING_FAILED
        verification.error_message = str(exc)
        verification.explanation = str(exc)
        verification.save(update_fields=['verification_status', 'error_message', 'explanation', 'updated_at'])
    except FaceModelUnavailableError as exc:
        verification.verification_status = FaceVerificationStatus.PROCESSING_FAILED
        verification.liveness_status = LivenessStatus.LIVENESS_UNAVAILABLE
        verification.error_message = str(exc)
        verification.explanation = str(exc)
        verification.save(update_fields=['verification_status', 'liveness_status', 'error_message', 'explanation', 'updated_at'])
    except Exception:
        # Never leak biometric paths or image bytes in error traces
        verification.verification_status = FaceVerificationStatus.PROCESSING_FAILED
        verification.error_message = 'Face verification processing failed unexpectedly.'
        verification.explanation = 'Face verification could not complete. Please retry or escalate to manual review.'
        verification.save(update_fields=['verification_status', 'error_message', 'explanation', 'updated_at'])

    record_audit_event(
        AuditEventType.FACE_VERIFICATION_FAILED,
        user=user,
        entity_type='face_verification',
        entity_id=str(verification.id),
        request=request,
        metadata={
            'screening_id': str(screening.id),
            'verification_status': verification.verification_status,
        },
    )
    return verification
