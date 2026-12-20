"""Thin Django adapter connecting private documents to the independent repo-root ai/ engine."""

from __future__ import annotations

import io
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import cv2
import numpy as np
import pymupdf
from django.conf import settings
from django.db import close_old_connections, connection, models, transaction
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.documents.models import Document
from apps.documents.storage import private_document_storage
from apps.forensics.models import (
    AIForensicAnalysis,
    AIForensicAssessment,
    AIForensicStatus,
    ForensicAnalysis,
    ForensicDetectionType,
)
from apps.forensics.services.evidence import _safe_resolve
from apps.ocr.models import OCRResult
from apps.ocr.services.mrz import _looks_like_mrz_line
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


def _collect_region_context(document: Document, page_num: int, img_w: int, img_h: int) -> dict:
    """Reuse existing persisted OCR text/MRZ boxes and Phase 4 portrait/stamp boxes for region-aware analysis."""
    ctx: dict[str, list] = {
        'portrait_regions': [],
        'secondary_portrait_regions': [],
        'stamp_regions': [],
        'text_regions': [],
        'mrz_regions': [],
    }

    # 1. Reuse latest persisted OCRResult boxes for this page (scaled from OCR image size to current page frame)
    ocr_res = OCRResult.objects.filter(document=document).order_by('-created_at').first()
    if ocr_res and isinstance(ocr_res.pages_data, list):
        page_entry = next((p for p in ocr_res.pages_data if int(p.get('page', 1)) == int(page_num)), None)
        if page_entry:
            pw = float(page_entry.get('width') or img_w)
            ph = float(page_entry.get('height') or img_h)
            sx, sy = img_w / max(1.0, pw), img_h / max(1.0, ph)
            for ln in page_entry.get('lines') or []:
                raw_box = ln.get('box')
                if not raw_box or len(raw_box) < 4:
                    continue
                xs = [float(pt[0]) * sx for pt in raw_box]
                ys = [float(pt[1]) * sy for pt in raw_box]
                box_dict = {
                    'x1': max(0, int(round(min(xs)))),
                    'y1': max(0, int(round(min(ys)))),
                    'x2': min(img_w, int(round(max(xs)))),
                    'y2': min(img_h, int(round(max(ys)))),
                    'image_width': img_w,
                    'image_height': img_h,
                }
                if _looks_like_mrz_line(ln.get('text', '')):
                    ctx['mrz_regions'].append(box_dict)
                else:
                    ctx['text_regions'].append(box_dict)

    # 2. Reuse latest Phase 4 portrait & stamp findings for this exact page (never cross-page!)
    forensic_match = None
    for fa in ForensicAnalysis.objects.filter(document=document).prefetch_related('findings').order_by('-version'):
        if int((fa.summary or {}).get('analyzed_page') or 1) == int(page_num):
            forensic_match = fa
            break
    if forensic_match:
        for finding in forensic_match.findings.all():
            if finding.detection_type == ForensicDetectionType.PORTRAIT and finding.bounding_box:
                ctx['portrait_regions'].append(finding.bounding_box)
            elif finding.detection_type == ForensicDetectionType.STAMP_SIGNATURE:
                for reg in (finding.algorithm_output or {}).get('regions') or []:
                    if isinstance(reg, dict):
                        ctx['stamp_regions'].append(reg)

    return ctx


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
        region_context = _collect_region_context(document, page_num, int(rgb.shape[1]), int(rgb.shape[0]))

        try:
            prediction = adapter.predict(rgb, source_format=fmt, page=page_num, region_context=region_context)
        except TypeError:
            # Backward compatibility for minimal mock/custom adapters in isolated tests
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


def run_ai_forensic_analysis_pages(
    *,
    document: Document,
    user,
    pages: list[int],
    model_name: str | None = None,
    request=None,
) -> list[AIForensicAnalysis]:
    """Run independent AI forensic inference across multiple PDF pages in one batch.

    When running outside an uncommitted atomic transaction (normal HTTP requests), pages
    are submitted concurrently via ThreadPoolExecutor so PDF rendering, preprocessing, region
    lookup, and PNG persistence overlap while the model adapter's internal lock keeps PyTorch
    forward passes and module scoping thread-safe.
    """
    unique_pages: list[int] = []
    seen: set[int] = set()
    for p in pages:
        pn = int(p)
        if pn not in seen:
            seen.add(pn)
            unique_pages.append(pn)

    if not unique_pages:
        return []

    if len(unique_pages) == 1 or connection.in_atomic_block:
        return [
            run_ai_forensic_analysis(
                document=document,
                user=user,
                page_num=pn,
                model_name=model_name,
                request=request,
            )
            for pn in unique_pages
        ]

    # Note: request metadata is read-only; close each worker thread's DB connection cleanly.
    def _worker(pn: int) -> AIForensicAnalysis:
        close_old_connections()
        try:
            return run_ai_forensic_analysis(
                document=document,
                user=user,
                page_num=pn,
                model_name=model_name,
                request=request,
            )
        finally:
            close_old_connections()

    results_by_page: dict[int, AIForensicAnalysis] = {}
    max_workers = min(len(unique_pages), 2)
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_map = {executor.submit(_worker, pn): pn for pn in unique_pages}
        for future in as_completed(future_map):
            pn = future_map[future]
            results_by_page[pn] = future.result()

    return [results_by_page[pn] for pn in unique_pages]
