"""End-to-end OCR orchestration pipeline for private VeriShield AI documents."""

import time

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.documents.models import Document
from apps.ocr.models import ExtractedField, OCRJob, OCRJobStatus, OCRResult
from apps.screenings.models import Screening, ScreeningStatus

from .classifier import classify_document_with_profile
from .engine import get_engine_version, run_multilingual_ocr_on_page
from .extractor import extract_structured_fields, mask_sensitive_text_for_aadhaar
from .language import detect_language_and_script
from .mrz import parse_mrz
from .preprocessing import OCRProcessingError, load_document_pages, preprocess_page


def process_document_ocr(
    document,
    user,
    screening: Screening | None = None,
    request=None,
    language_hint: str = 'auto',
    engine_preference: str = 'auto',
    translate: bool = False,
) -> OCRJob:
    """Execute the full OCR pipeline on a private document and persist versioned results."""
    with transaction.atomic():
        Document.objects.select_for_update().get(pk=document.pk)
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
            engine_name=getattr(settings, 'OCR_ENGINE_NAME', 'Hybrid-RapidOCR-Tesseract'),
            engine_version=get_engine_version(),
            selected_backend=engine_preference or 'auto',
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
        used_engines = []
        used_models = []
        probe_notes = []

        for idx, bgr_img in enumerate(raw_pages, start=1):
            pre = preprocess_page(bgr_img, job_id=job.id, page_num=idx)
            if pre['processed_rel_path']:
                processed_paths.append(pre['processed_rel_path'])

            page_out = run_multilingual_ocr_on_page(
                pre,
                language_hint=language_hint,
                engine_preference=engine_preference,
            )
            page_lines = page_out['lines']
            all_lines.extend(page_lines)

            if page_out.get('engine_name') and page_out['engine_name'] not in used_engines:
                used_engines.append(page_out['engine_name'])
            if page_out.get('model_version') and page_out['model_version'] not in used_models:
                used_models.append(page_out['model_version'])
            if page_out.get('probe'):
                probe_notes.append({'page': idx, **page_out['probe']})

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
                    'engine_name': page_out.get('engine_name', ''),
                    'model_version': page_out.get('model_version', ''),
                    'lines': page_lines,
                }
            )

        raw_text = '\n'.join(ln['text'] for ln in all_lines)
        avg_confidence = (
            round(sum(ln['confidence'] for ln in all_lines) / len(all_lines), 2)
            if all_lines
            else None
        )

        lang_info = detect_language_and_script(raw_text, all_lines)
        lang_details = {
            'languages': lang_info.get('detected_languages', []),
            'language_entries': lang_info.get('languages', []),
            'scripts': lang_info.get('detected_scripts', []),
            'script_counts': lang_info.get('script_counts', {}),
            'is_mixed_language': lang_info.get('is_mixed_language', False),
            'primary_language': lang_info.get('detected_language_name', 'Unknown'),
            'probes': probe_notes,
            'language_hint': language_hint,
            'translation_requested': bool(translate),
        }

        mrz_data = parse_mrz(all_lines)
        detected_type, doc_subtype, cls_conf, cls_status = classify_document_with_profile(
            raw_text=raw_text,
            mrz_data=mrz_data,
            declared_type=document.document_type,
        )
        # Override mismatched default declared type when genuine Aadhaar evidence is classified without MRZ
        if (
            detected_type == 'AADHAAR'
            and not mrz_data.get('detected')
            and (cls_status == 'CLASSIFIED' or document.document_type in {'OTHER', 'NATIONAL_ID', 'AADHAAR'})
        ):
            extraction_type = 'AADHAAR'
            doc_subtype = 'AADHAAR'
        elif cls_status == 'CLASSIFIED' and detected_type != 'OTHER':
            extraction_type = detected_type
        else:
            extraction_type = document.document_type if document.document_type != 'OTHER' else detected_type

        if extraction_type == 'AADHAAR':
            mrz_data = {'detected': False, 'applicable': False, 'reason': 'Not applicable for Aadhaar documents.'}

        fields = extract_structured_fields(
            document_type=extraction_type,
            lines=all_lines,
            mrz_data=mrz_data,
            default_language=lang_info['detected_language'],
            translate=translate,
        )

        # Mask sensitive 12-digit Aadhaar numbers across raw text & page payloads by default
        persisted_raw_text = mask_sensitive_text_for_aadhaar(raw_text) if extraction_type == 'AADHAAR' else raw_text
        if extraction_type == 'AADHAAR':
            for pmeta in pages_meta:
                for pln in pmeta.get('lines', []):
                    pln['text'] = mask_sensitive_text_for_aadhaar(pln.get('text', ''))

        field_confs = [
            float(f['field_confidence'])
            for f in fields
            if f.get('extracted_value') and f.get('field_confidence') is not None
        ]
        avg_field_conf = round(sum(field_confs) / len(field_confs), 2) if field_confs else None

        duration_ms = int((time.perf_counter() - t_start) * 1000)

        with transaction.atomic():
            ocr_result = OCRResult.objects.create(
                job=job,
                document=document,
                raw_text=persisted_raw_text,
                pages_data=pages_meta,
                average_confidence=avg_confidence,
                field_extraction_confidence=avg_field_conf,
                detected_language=lang_info['detected_language'],
                detected_language_name=lang_info['detected_language_name'],
                detected_languages=lang_info.get('detected_languages', []),
                detected_script=lang_info['detected_script'],
                detected_scripts=lang_info.get('detected_scripts', []),
                language_confidence=lang_info['language_confidence'],
                is_mixed_language=lang_info['is_mixed_language'],
                is_rtl=lang_info['is_rtl'],
                language_details=lang_details,
                detected_document_type=detected_type,
                document_subtype=doc_subtype,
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
                        normalized_value=f.get('normalized_value', ''),
                        transliterated_value=f.get('transliterated_value', ''),
                        translated_value=f.get('translated_value', ''),
                        source_language=f.get('source_language', ''),
                        confidence=f['confidence'],
                        field_confidence=f.get('field_confidence'),
                        source_page=f['source_page'],
                        bounding_box=f['bounding_box'],
                        extraction_status=f['extraction_status'],
                    )
                    for f in fields
                ]
            )

            # Populate masked document_number and sync classified AADHAAR document type
            doc_updates = []
            if extraction_type == 'AADHAAR' and cls_status == 'CLASSIFIED' and document.document_type != 'AADHAAR':
                document.document_type = 'AADHAAR'
                doc_updates.append('document_type')
            if not document.document_number or extraction_type == 'AADHAAR':
                doc_num_hit = next(
                    (f for f in fields if f['field_name'] == 'document_number' and f['extracted_value']),
                    None,
                )
                if doc_num_hit and document.document_number != doc_num_hit['extracted_value'][:100]:
                    document.document_number = doc_num_hit['extracted_value'][:100]
                    doc_updates.append('document_number')
            if doc_updates:
                doc_updates.append('updated_at')
                document.save(update_fields=doc_updates)

            job.status = OCRJobStatus.COMPLETED
            job.engine_name = '+'.join(used_engines)[:64] if used_engines else job.engine_name
            job.model_version = '+'.join(used_models)[:128] if used_models else ''
            job.page_count = len(raw_pages)
            job.duration_ms = duration_ms
            job.completed_at = timezone.now()
            job.save(
                update_fields=[
                    'status',
                    'engine_name',
                    'model_version',
                    'page_count',
                    'duration_ms',
                    'completed_at',
                ]
            )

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
                'detected_language': lang_info['detected_language'],
                'detected_script': lang_info['detected_script'],
                'is_rtl': lang_info['is_rtl'],
                'model_version': job.model_version,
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
