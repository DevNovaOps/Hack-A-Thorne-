"""Thin Django adapter connecting private documents to the independent repo-root ai/ engine."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from django.conf import settings
from django.db import models, transaction
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.documents.models import Document
from apps.documents.storage import private_document_storage
from apps.forensics.models import (
    AIForensicAnalysis,
    AIForensicAssessment,
    AIForensicStatus,
)
from apps.forensics.services.evidence import _safe_resolve
from apps.screenings.models import Screening

REPO_ROOT = Path(settings.BASE_DIR).resolve().parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


def _save_ai_artifact(analysis_id, filename: str, bgr_image: np.ndarray) -> str:
    rel_dir = Path('ai_forensics') / str(analysis_id)
    out_dir = _safe_resolve(str(rel_dir))
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = _safe_resolve(str(rel_dir / filename))
    ok = cv2.imwrite(str(out_path), bgr_image)
    if not ok:
        raise RuntimeError(f'Failed to persist AI evidence image: {filename}')
    return str(rel_dir / filename).replace('\\', '/')


def _decode_document_page_to_rgb(document: Document, raw_bytes: bytes, page_num: int) -> tuple[np.ndarray, str, str]:
    """Decode an authorized private PDF page or image into RGB uint8 without altering the original file.

    Returns (rgb_array, ai_source_format, input_source_type).
    """
    max_dim = int(getattr(settings, 'FORENSICS_MAX_IMAGE_DIM', 2200))
    if document.mime_type == 'application/pdf':
        with pymupdf.open(stream=raw_bytes, filetype='pdf') as pdf_doc:
            if page_num < 1 or page_num > pdf_doc.page_count:
                raise ValueError(f'Requested page {page_num} is out of range (1–{pdf_doc.page_count}).')
            # Match DocumentPageImageView dpi=180 + max_dim clamp for exact overlay coordinate alignment
            pix = pdf_doc[page_num - 1].get_pixmap(dpi=180, alpha=False)
            rgb = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n).copy()
        h, w = rgb.shape[:2]
        if max(h, w) > max_dim:
            scale = float(max_dim) / float(max(h, w))
            rgb = cv2.resize(rgb, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        return rgb, 'PDF_RENDERED_PAGE', 'pdf_rendered_page'

    if page_num != 1:
        raise ValueError('Image documents contain only 1 page.')

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            oriented = ImageOps.exif_transpose(img).convert('RGB')
            rgb = np.asarray(oriented, dtype=np.uint8)
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError(f'Unable to decode image document: {exc}') from exc

    fmt = 'PNG' if document.mime_type == 'image/png' else 'JPEG'
    return rgb, fmt, 'original_image'


def get_ai_models_status() -> dict:
    """Return honest model registry + hardware status without loading model weights."""
    from ai.src import get_device_info, list_models

    return {
        'device_info': get_device_info(),
        'models': list_models(),
    }


def run_ai_forensic_analysis(
    *,
    document: Document,
    user,
    page_num: int = 1,
    model_name: str | None = None,
    request=None,
) -> AIForensicAnalysis:
    """Execute independent AI forensic inference and persist versioned results + private artifacts."""
    from ai.src import (
        CheckpointIntegrityError,
        CheckpointMissingError,
        DependencyMissingError,
        InvalidInputError,
        ModelUnavailableError,
        UnsupportedFormatError,
        get_model,
    )

    selected_model = (model_name or getattr(settings, 'AI_DEFAULT_MODEL', 'trufor') or 'trufor').strip().lower()
    linked_screening = (
        Screening.objects.filter(document=document, user=user).order_by('-created_at').first()
    )

    with transaction.atomic():
        Document.objects.select_for_update().get(pk=document.pk)
        last_ver = (
            AIForensicAnalysis.objects.filter(
                document=document,
                page_num=page_num,
                model_name=selected_model,
            ).aggregate(m=models.Max('version'))['m']
            or 0
        )
        analysis = AIForensicAnalysis.objects.create(
            document=document,
            screening=linked_screening,
            user=user,
            version=last_ver + 1,
            page_num=page_num,
            input_source_type='pdf_rendered_page' if document.mime_type == 'application/pdf' else 'original_image',
            model_name=selected_model,
            status=AIForensicStatus.ANALYSIS_FAILED,
            assessment=AIForensicAssessment.FAILED,
        )

    record_audit_event(
        AuditEventType.AI_FORENSIC_STARTED,
        user=user,
        entity_type='ai_forensic_analysis',
        entity_id=str(analysis.id),
        request=request,
        metadata={
            'document_id': str(document.id),
            'page_num': page_num,
            'model_name': selected_model,
            'version': analysis.version,
        },
    )

    try:
        adapter = get_model(selected_model)
        meta = adapter.get_model_metadata()
        analysis.model_version = meta.version
        analysis.device = meta.device

        with private_document_storage.open_file(document.file_path) as fh:
            raw_bytes = fh.read()
        rgb, fmt, source_type = _decode_document_page_to_rgb(document, raw_bytes, page_num)
        analysis.input_source_type = source_type

        prediction = adapter.predict(rgb, source_format=fmt, page=page_num)

        loc_img = adapter.generate_localization_map(prediction)
        rel_img = adapter.generate_reliability_map(prediction)
        loc_path = _save_ai_artifact(analysis.id, 'localization_heatmap.png', loc_img) if loc_img is not None else ''
        rel_path = _save_ai_artifact(analysis.id, 'reliability_map.png', rel_img) if rel_img is not None else ''

        analysis.model_version = prediction.model_version
        analysis.checkpoint_identifier = prediction.checkpoint_identifier
        analysis.device = prediction.device
        analysis.status = AIForensicStatus.COMPLETED
        analysis.assessment = prediction.assessment
        analysis.manipulation_score = prediction.manipulation_score
        analysis.inference_time_ms = prediction.inference_time_ms
        analysis.regions = prediction.regions
        analysis.localization_artifact_path = loc_path
        analysis.reliability_artifact_path = rel_path
        analysis.raw_metadata = {
            **prediction.raw_metadata,
            'input_source_type': source_type,
            'input_width': prediction.input_width,
            'input_height': prediction.input_height,
            'original_width': prediction.original_width,
            'original_height': prediction.original_height,
        }
        analysis.save()

        record_audit_event(
            AuditEventType.AI_FORENSIC_COMPLETED,
            user=user,
            entity_type='ai_forensic_analysis',
            entity_id=str(analysis.id),
            request=request,
            metadata={
                'document_id': str(document.id),
                'page_num': page_num,
                'model_name': analysis.model_name,
                'assessment': analysis.assessment,
                'device': analysis.device,
                'inference_time_ms': analysis.inference_time_ms,
            },
        )
        return analysis

    except (CheckpointMissingError, CheckpointIntegrityError, DependencyMissingError, ModelUnavailableError) as exc:
        analysis.status = AIForensicStatus.MODEL_UNAVAILABLE
        analysis.assessment = AIForensicAssessment.UNAVAILABLE
        analysis.error_message = str(exc)
        analysis.save(update_fields=['model_version', 'device', 'status', 'assessment', 'error_message'])
    except UnsupportedFormatError as exc:
        analysis.status = AIForensicStatus.UNSUPPORTED_FORMAT
        analysis.assessment = AIForensicAssessment.UNAVAILABLE
        analysis.error_message = str(exc)
        analysis.save(update_fields=['model_version', 'device', 'status', 'assessment', 'error_message'])
    except (InvalidInputError, ValueError, FileNotFoundError) as exc:
        analysis.status = AIForensicStatus.ANALYSIS_FAILED
        analysis.assessment = AIForensicAssessment.FAILED
        analysis.error_message = str(exc)
        analysis.save(update_fields=['model_version', 'device', 'status', 'assessment', 'error_message'])
    except Exception as exc:
        analysis.status = AIForensicStatus.ANALYSIS_FAILED
        analysis.assessment = AIForensicAssessment.FAILED
        analysis.error_message = f'AI forensic inference failed: {exc}'
        analysis.save(update_fields=['model_version', 'device', 'status', 'assessment', 'error_message'])

    record_audit_event(
        AuditEventType.AI_FORENSIC_FAILED,
        user=user,
        entity_type='ai_forensic_analysis',
        entity_id=str(analysis.id),
        request=request,
        metadata={
            'document_id': str(document.id),
            'page_num': page_num,
            'model_name': analysis.model_name,
            'status': analysis.status,
        },
    )
    return analysis
