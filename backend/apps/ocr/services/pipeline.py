"""End-to-end OCR orchestration pipeline for private VeriShield AI documents."""

import time

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.ocr.models import ExtractedField, OCRJob, OCRJobStatus, OCRResult
from apps.screenings.models import Screening, ScreeningStatus

from .classifier import classify_document
from .engine import get_engine_version, run_ocr_on_page
from .extractor import extract_structured_fields
from .mrz import parse_mrz
from .preprocessing import OCRProcessingError, load_document_pages, preprocess_page


def process_document_ocr(document, user, screening: Screening | None = None, request=None) -> OCRJob:
    """Execute the full OCR pipeline on a private document and persist versioned results."""
    last_version = (
        OCRJob.objects.filter(document=document).aggregate(max_v=Max('version')).get('max_v') or 0
    )
    next_version = last_version + 1

    if screening is None:
        screening = Screening.objects.filter(document=document, user=user).order_by('-created_at').first()

    job = OCRJob.objects.create(
        document=document,
        screening=screening,
        user=user,
        version=next_version,
        status=OCRJobStatus.PROCESSING,
        engine_name=getattr(settings, 'OCR_ENGINE_NAME', 'RapidOCR-PPOCRv4'),
        engine_version=get_engine_version(),
        started_at=timezone.now(),
    )

    if screening is not None:
        screening.screening_status = ScreeningStatus.PROCESSING
        screening.save(update_fields=['screening_status', 'updated_at'])

    record_audit_event(
        AuditEventType.OCR_STARTED,
        user=user,
        request=request,
        entity_type='ocr_job',
        entity_id=str(job.id),
        metadata={
            'job_id': str(job.id),
            'document_id': str(document.id),
            'version': next_version,
        },
    )

    t_start = time.perf_counter()
    try:
        raw_pages = load_document_pages(document)
        all_lines = []
        pages_meta = []
        processed_paths = []

        for idx, bgr_img in enumerate(raw_pages, start=1):
            pre = preprocess_page(bgr_img, job_id=job.id, page_num=idx)
            if pre['processed_rel_path']:
                processed_paths.append(pre['processed_rel_path'])

            page_lines = run_ocr_on_page(pre)
            all_lines.extend(page_lines)

            page_avg = (
                round(sum(ln['confidence'] for ln in page_lines) / len(page_lines), 2)
                if page_lines
                else None
            )
            pages_meta.append(
                {
                    'page': idx,
                    'width': pre['width'],
                    'height': pre['height'],
                    'line_count': len(page_lines),
                    'average_confidence': page_avg,
                    'lines': page_lines,
                }
            )

        raw_text = '\n'.join(ln['text'] for ln in all_lines)
        avg_confidence = (
            round(sum(ln['confidence'] for ln in all_lines) / len(all_lines), 2)
            if all_lines
            else None
        )

        mrz_data = parse_mrz(all_lines)
        detected_type, cls_conf, cls_status = classify_document(
            raw_text=raw_text,
            mrz_data=mrz_data,
            declared_type=document.document_type,
        )
        extraction_type = document.document_type if document.document_type != 'OTHER' else detected_type
        fields = extract_structured_fields(
            document_type=extraction_type,
            lines=all_lines,
            mrz_data=mrz_data,
        )

        duration_ms = int((time.perf_counter() - t_start) * 1000)

        with transaction.atomic():
            ocr_result = OCRResult.objects.create(
                job=job,
                document=document,
                raw_text=raw_text,
                pages_data=pages_meta,
                average_confidence=avg_confidence,
                detected_document_type=detected_type,
                classification_confidence=cls_conf,
                classification_status=cls_status,
                mrz_detected=bool(mrz_data.get('detected')),
                mrz_data=mrz_data,
                processed_image_paths=processed_paths,
            )

            ExtractedField.objects.bulk_create(
                [
                    ExtractedField(
                        ocr_result=ocr_result,
                        field_name=f['field_name'],
                        field_label=f['field_label'],
                        extracted_value=f['extracted_value'],
                        confidence=f['confidence'],
                        source_page=f['source_page'],
                        bounding_box=f['bounding_box'],
                        extraction_status=f['extraction_status'],
                    )
                    for f in fields
                ]
            )

            # Populate document_number if cleanly extracted and not yet recorded
            if not document.document_number:
                doc_num_hit = next(
                    (f for f in fields if f['field_name'] == 'document_number' and f['extracted_value']),
                    None,
                )
                if doc_num_hit:
                    document.document_number = doc_num_hit['extracted_value'][:100]
                    document.save(update_fields=['document_number', 'updated_at'])

            job.status = OCRJobStatus.COMPLETED
            job.page_count = len(raw_pages)
            job.duration_ms = duration_ms
            job.completed_at = timezone.now()
            job.save(update_fields=['status', 'page_count', 'duration_ms', 'completed_at'])

        record_audit_event(
            AuditEventType.OCR_COMPLETED,
            user=user,
            request=request,
            entity_type='ocr_job',
            entity_id=str(job.id),
            metadata={
                'job_id': str(job.id),
                'document_id': str(document.id),
                'page_count': job.page_count,
                'duration_ms': duration_ms,
                'detected_document_type': detected_type,
                'classification_status': cls_status,
                'mrz_detected': bool(mrz_data.get('detected')),
            },
        )
        return job

    except OCRProcessingError as exc:
        duration_ms = int((time.perf_counter() - t_start) * 1000)
        job.status = OCRJobStatus.FAILED
        job.duration_ms = duration_ms
        job.error_message = str(exc)
        job.completed_at = timezone.now()
        job.save(update_fields=['status', 'duration_ms', 'error_message', 'completed_at'])

        if screening is not None:
            screening.screening_status = ScreeningStatus.FAILED
            screening.save(update_fields=['screening_status', 'updated_at'])

        record_audit_event(
            AuditEventType.OCR_FAILED,
            user=user,
            request=request,
            entity_type='ocr_job',
            entity_id=str(job.id),
            metadata={'job_id': str(job.id), 'document_id': str(document.id)},
        )
        return job

    except Exception:
        duration_ms = int((time.perf_counter() - t_start) * 1000)
        job.status = OCRJobStatus.FAILED
        job.duration_ms = duration_ms
        job.error_message = 'Unexpected error during OCR processing.'
        job.completed_at = timezone.now()
        job.save(update_fields=['status', 'duration_ms', 'error_message', 'completed_at'])

        if screening is not None:
            screening.screening_status = ScreeningStatus.FAILED
            screening.save(update_fields=['screening_status', 'updated_at'])

        record_audit_event(
            AuditEventType.OCR_FAILED,
            user=user,
            request=request,
            entity_type='ocr_job',
            entity_id=str(job.id),
            metadata={'job_id': str(job.id), 'document_id': str(document.id)},
        )
        return job
