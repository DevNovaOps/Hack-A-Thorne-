"""Orchestration pipeline for Phase 4 document forensic & tampering analysis."""

import io
import logging
import time

logger = logging.getLogger(__name__)

import cv2
import numpy as np
import pymupdf
from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.documents.models import Document
from apps.documents.storage import private_document_storage
from apps.forensics.models import (
    ForensicAnalysis,
    ForensicAnalysisStatus,
    ForensicFinding,
    ForensicFindingStatus,
)
from apps.ocr.models import OCRResult
from apps.screenings.models import Screening

from .copy_move import analyze_copy_move
from .ela import analyze_ela
from .image_integrity import analyze_image_integrity
from .metadata import analyze_metadata
from .portrait_analysis import analyze_portrait_regions
from .stamp_analysis import analyze_stamps_and_signatures
from .text_analysis import analyze_text_regions


class ForensicProcessingError(Exception):
    """Raised when a document cannot be decoded safely for forensic analysis."""


def _load_original_bytes_and_page(document: Document, page_num: int = 1) -> tuple[bytes, np.ndarray, int]:
    """Read unmodified original private bytes and render requested page without overwriting originals."""
    try:
        with private_document_storage.open_file(document.file_path) as fh:
            raw_bytes = fh.read()
    except FileNotFoundError as exc:
        raise ForensicProcessingError('Original document file could not be located in private storage.') from exc

    if document.mime_type == 'application/pdf':
        try:
            with pymupdf.open(stream=raw_bytes, filetype='pdf') as pdf_doc:
                page_count = pdf_doc.page_count
                if page_count == 0:
                    raise ForensicProcessingError('PDF contains no pages.')
                idx = max(0, min(page_num - 1, page_count - 1))
                pix = pdf_doc[idx].get_pixmap(dpi=180, alpha=False)
                arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
                bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        except ForensicProcessingError:
            raise
        except Exception as exc:
            raise ForensicProcessingError('Failed to render PDF document for forensic inspection.') from exc
    else:
        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                oriented = ImageOps.exif_transpose(img).convert('RGB')
                rgb = np.asarray(oriented)
                bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
                page_count = 1
        except (UnidentifiedImageError, OSError) as exc:
            raise ForensicProcessingError('Corrupted or unreadable image file.') from exc

    max_dim = int(getattr(settings, 'FORENSICS_MAX_IMAGE_DIM', 2200))
    h, w = bgr.shape[:2]
    if max(h, w) > max_dim:
        scale = float(max_dim) / float(max(h, w))
        bgr = cv2.resize(bgr, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)

    return raw_bytes, bgr, page_count


def _derive_overall_status(findings: list[dict]) -> str:
    statuses = {f['status'] for f in findings}
    if ForensicFindingStatus.POTENTIAL_ANOMALY in statuses:
        return ForensicAnalysisStatus.POTENTIAL_ANOMALY
    if ForensicFindingStatus.NEEDS_REVIEW in statuses:
        return ForensicAnalysisStatus.NEEDS_REVIEW
    if statuses and statuses.issubset({ForensicFindingStatus.ANALYSIS_FAILED}):
        return ForensicAnalysisStatus.ANALYSIS_FAILED
    return ForensicAnalysisStatus.NO_ANOMALY_DETECTED


def run_forensic_analysis(
    document: Document,
    user,
    screening: Screening | None = None,
    page_num: int = 1,
    request=None,
) -> ForensicAnalysis:
    """Execute all forensic modules safely and persist versioned findings + private evidence."""
    engine_version = str(getattr(settings, 'FORENSICS_ENGINE_VERSION', 'verishield-forensics-1.0'))
    ocr_result = (
        OCRResult.objects.filter(document=document)
        .select_related('job')
        .order_by('-created_at')
        .first()
    )
    if screening is None:
        screening = Screening.objects.filter(document=document, user=user).order_by('-created_at').first()

    with transaction.atomic():
        Document.objects.select_for_update().get(pk=document.pk)
        last_ver = (
            ForensicAnalysis.objects.filter(document=document).aggregate(max_v=Max('version')).get('max_v') or 0
        )
        analysis = ForensicAnalysis.objects.create(
            document=document,
            screening=screening,
            ocr_result=ocr_result,
            user=user,
            version=last_ver + 1,
            status=ForensicAnalysisStatus.PROCESSING,
            engine_version=engine_version,
            started_at=timezone.now(),
        )

    record_audit_event(
        AuditEventType.FORENSIC_ANALYSIS_STARTED,
        user=user,
        request=request,
        entity_type='forensic_analysis',
        entity_id=str(analysis.id),
        metadata={'analysis_id': str(analysis.id), 'document_id': str(document.id), 'version': analysis.version},
    )

    t_start = time.perf_counter()
    try:
        raw_bytes, bgr, page_count = _load_original_bytes_and_page(document, page_num=page_num)
        h, w = bgr.shape[:2]

        all_findings: list[dict] = []
        evidence_paths: dict[str, str] = {}

        # 1. Error Level Analysis (JPEG only; honest NOT_APPLICABLE for PNG/PDF)
        ela_out = analyze_ela(raw_bytes, document.mime_type, analysis.id, page_num=page_num)
        all_findings.extend(ela_out['findings'])
        evidence_paths.update(ela_out['evidence_paths'])
        ela_gray = ela_out['ela_gray']
        if ela_gray is not None and (ela_gray.shape[0] != h or ela_gray.shape[1] != w):
            ela_gray_resized = cv2.resize(ela_gray, (w, h), interpolation=cv2.INTER_AREA)
        else:
            ela_gray_resized = ela_gray

        # 2. Metadata inspection
        meta_findings = analyze_metadata(raw_bytes, document.mime_type, document.original_filename)
        all_findings.extend(meta_findings)

        # 3. Copy-move detection (ORB + displacement clustering)
        cm_out = analyze_copy_move(bgr, analysis.id, page_num=page_num)
        all_findings.extend(cm_out['findings'])
        evidence_paths.update(cm_out['evidence_paths'])

        # 4. Image integrity analysis (local noise MAD + JPEG blockiness)
        int_out = analyze_image_integrity(bgr, document.mime_type, analysis.id, page_num=page_num)
        all_findings.extend(int_out['findings'])
        evidence_paths.update(int_out['evidence_paths'])

        # 5. OCR-coupled text region consistency analysis
        text_out = analyze_text_regions(bgr, ocr_result, ela_gray_resized, analysis.id, page_num=page_num)
        all_findings.extend(text_out['findings'])
        evidence_paths.update(text_out['evidence_paths'])

        # 6. Portrait region localization & consistency (no face matching — Phase 5)
        port_out = analyze_portrait_regions(bgr, ela_gray_resized, analysis.id, page_num=page_num)
        all_findings.extend(port_out['findings'])
        evidence_paths.update(port_out['evidence_paths'])

        # 7. Preliminary stamp & ink region analysis
        stamp_out = analyze_stamps_and_signatures(bgr, ela_gray_resized, analysis.id, page_num=page_num)
        all_findings.extend(stamp_out['findings'])
        evidence_paths.update(stamp_out['evidence_paths'])

        overall_status = _derive_overall_status(all_findings)
        counts = {
            'total_findings': len(all_findings),
            'no_anomaly_detected': sum(1 for f in all_findings if f['status'] == ForensicFindingStatus.NO_ANOMALY_DETECTED),
            'potential_anomaly': sum(1 for f in all_findings if f['status'] == ForensicFindingStatus.POTENTIAL_ANOMALY),
            'needs_review': sum(1 for f in all_findings if f['status'] == ForensicFindingStatus.NEEDS_REVIEW),
            'not_applicable': sum(1 for f in all_findings if f['status'] == ForensicFindingStatus.NOT_APPLICABLE),
            'analysis_failed': sum(1 for f in all_findings if f['status'] == ForensicFindingStatus.ANALYSIS_FAILED),
        }
        summary = {
            **counts,
            'mime_type': document.mime_type,
            'analyzed_page': int(page_num),
            'page_count': int(page_count),
            'image_width': int(w),
            'image_height': int(h),
            'ocr_coupled': ocr_result is not None,
            'limitations': [
                'A forensic anomaly is an indicator requiring human review, not proof of forgery.',
                'No artificial probability or fraud risk score is computed from heuristic checks.',
                'Face identity verification belongs to Phase 5.',
            ],
        }
        duration_ms = int((time.perf_counter() - t_start) * 1000)

        with transaction.atomic():
            ForensicFinding.objects.bulk_create(
                [
                    ForensicFinding(
                        analysis=analysis,
                        detection_type=f['detection_type'],
                        status=f['status'],
                        severity=f['severity'],
                        title=f['title'],
                        confidence=f['confidence'],
                        description=f['description'],
                        algorithm_output=f['algorithm_output'],
                        evidence_reference=f['evidence_reference'],
                        bounding_box=f['bounding_box'],
                    )
                    for f in all_findings
                ]
            )
            analysis.status = overall_status
            analysis.summary = summary
            analysis.evidence_paths = evidence_paths
            analysis.duration_ms = duration_ms
            analysis.completed_at = timezone.now()
            analysis.save(
                update_fields=['status', 'summary', 'evidence_paths', 'duration_ms', 'completed_at']
            )

        record_audit_event(
            AuditEventType.FORENSIC_ANALYSIS_COMPLETED,
            user=user,
            request=request,
            entity_type='forensic_analysis',
            entity_id=str(analysis.id),
            metadata={
                'analysis_id': str(analysis.id),
                'document_id': str(document.id),
                'status': overall_status,
                'potential_anomaly': counts['potential_anomaly'],
                'needs_review': counts['needs_review'],
                'duration_ms': duration_ms,
                'mime_type': document.mime_type,
            },
        )
        return analysis

    except ForensicProcessingError as exc:
        duration_ms = int((time.perf_counter() - t_start) * 1000)
        analysis.status = ForensicAnalysisStatus.ANALYSIS_FAILED
        analysis.duration_ms = duration_ms
        analysis.error_message = str(exc)
        analysis.completed_at = timezone.now()
        analysis.save(update_fields=['status', 'duration_ms', 'error_message', 'completed_at'])
        record_audit_event(
            AuditEventType.FORENSIC_ANALYSIS_FAILED,
            user=user,
            request=request,
            entity_type='forensic_analysis',
            entity_id=str(analysis.id),
            metadata={'analysis_id': str(analysis.id), 'document_id': str(document.id)},
        )
        return analysis

    except Exception:
        logger.exception('Unexpected forensic analysis error for document_id=%s', document.id)
        duration_ms = int((time.perf_counter() - t_start) * 1000)
        analysis.status = ForensicAnalysisStatus.ANALYSIS_FAILED
        analysis.duration_ms = duration_ms
        analysis.error_message = 'Unexpected error during forensic analysis.'
        analysis.completed_at = timezone.now()
        analysis.save(update_fields=['status', 'duration_ms', 'error_message', 'completed_at'])
        record_audit_event(
            AuditEventType.FORENSIC_ANALYSIS_FAILED,
            user=user,
            request=request,
            entity_type='forensic_analysis',
            entity_id=str(analysis.id),
            metadata={'analysis_id': str(analysis.id), 'document_id': str(document.id)},
        )
        return analysis
