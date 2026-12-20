"""Batch enrichment & secure person-photo resolution for Screenings and Cases (zero N+1)."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import pymupdf
from django.db.models import Count
from PIL import Image, ImageOps

from apps.documents.storage import private_document_storage
from apps.face_verification.models import FaceVerification
from apps.face_verification.services import _safe_resolve as _resolve_selfie_path
from apps.face_verification.services import open_private_selfie
from apps.forensics.models import AIForensicAnalysis, ForensicAnalysis, ForensicDetectionType, ForensicFinding
from apps.ocr.models import ExtractedField, OCRResult
from apps.reports.services.masking import mask_identifier
from apps.risk_assessment.models import RiskAssessment
from apps.risk_assessment.services.configuration import SCORING_VERSION
from apps.validation.models import DocumentValidationResult
from apps.watchlist.models import WatchlistMatch

from .models import Screening

_OCR_FIELD_KEYS = {
    'full_name',
    'given_names',
    'surname',
    'document_number',
    'passport_number',
    'visa_number',
    'aadhaar_number',
    'id_number',
    'license_number',
    'licence_number',
    'nationality',
    'date_of_birth',
    'sex',
    'gender',
    'expiry_date',
}


def _selfie_file_exists(rel_path: str) -> bool:
    if not rel_path:
        return False
    try:
        return _resolve_selfie_path(rel_path).is_file()
    except Exception:
        return False


def build_screening_enrichments(screenings: list[Screening]) -> dict[str, dict[str, Any]]:
    """Return a dict keyed by str(screening.id) with real OCR, photo, risk, decision, and watchlist fields."""
    if not screenings:
        return {}

    screening_ids = [s.id for s in screenings]
    doc_ids = list({s.document_id for s in screenings if s.document_id})

    # Latest OCRResult per document
    latest_ocr_by_doc: dict[Any, OCRResult] = {}
    for ocr in (
        OCRResult.objects.filter(document_id__in=doc_ids)
        .order_by('document_id', '-created_at')
    ):
        if ocr.document_id not in latest_ocr_by_doc:
            latest_ocr_by_doc[ocr.document_id] = ocr

    ocr_ids = [o.id for o in latest_ocr_by_doc.values()]
    fields_by_ocr: dict[Any, dict[str, str]] = {}
    if ocr_ids:
        for f in ExtractedField.objects.filter(ocr_result_id__in=ocr_ids, field_name__in=_OCR_FIELD_KEYS):
            val = (f.extracted_value or '').strip()
            if val:
                fields_by_ocr.setdefault(f.ocr_result_id, {})[f.field_name] = val

    # Latest FaceVerification per screening (prefer one with an existing selfie if latest lacks it)
    latest_fv_by_scr: dict[Any, FaceVerification] = {}
    selfie_fv_by_scr: dict[Any, FaceVerification] = {}
    for fv in (
        FaceVerification.objects.filter(screening_id__in=screening_ids)
        .order_by('screening_id', '-version', '-created_at')
    ):
        if fv.screening_id not in latest_fv_by_scr:
            latest_fv_by_scr[fv.screening_id] = fv
        if fv.screening_id not in selfie_fv_by_scr and _selfie_file_exists(fv.selfie_storage_path):
            selfie_fv_by_scr[fv.screening_id] = fv

    # Documents with a genuinely detected portrait bounding box (fallback only when no selfie exists)
    portrait_doc_ids = set(
        ForensicFinding.objects.filter(
            analysis__document_id__in=doc_ids,
            detection_type=ForensicDetectionType.PORTRAIT,
            bounding_box__isnull=False,
        ).values_list('analysis__document_id', flat=True)
    )

    # Latest RiskAssessment per screening
    latest_risk_by_scr: dict[Any, RiskAssessment] = {}
    for ra in (
        RiskAssessment.objects.filter(screening_id__in=screening_ids)
        .order_by('screening_id', '-version', '-created_at')
    ):
        if ra.screening_id not in latest_risk_by_scr:
            latest_risk_by_scr[ra.screening_id] = ra

    # Latest module timestamps per document/screening for accurate stale detection
    latest_val_ts_by_doc: dict[Any, Any] = {}
    for v in (
        DocumentValidationResult.objects.filter(document_id__in=doc_ids)
        .order_by('document_id', '-created_at')
        .values('document_id', 'created_at')
    ):
        if v['document_id'] not in latest_val_ts_by_doc:
            latest_val_ts_by_doc[v['document_id']] = v['created_at']

    latest_fa_ts_by_doc: dict[Any, Any] = {}
    for fa in (
        ForensicAnalysis.objects.filter(document_id__in=doc_ids)
        .order_by('document_id', '-created_at')
        .values('document_id', 'completed_at', 'created_at')
    ):
        if fa['document_id'] not in latest_fa_ts_by_doc:
            latest_fa_ts_by_doc[fa['document_id']] = fa['completed_at'] or fa['created_at']

    latest_ai_ts_by_doc: dict[Any, Any] = {}
    for ai in (
        AIForensicAnalysis.objects.filter(document_id__in=doc_ids)
        .order_by('document_id', '-created_at')
        .values('document_id', 'created_at')
    ):
        if ai['document_id'] not in latest_ai_ts_by_doc:
            latest_ai_ts_by_doc[ai['document_id']] = ai['created_at']

    # Watchlist match counts per screening
    wl_counts = {
        row['screening_id']: row['cnt']
        for row in (
            WatchlistMatch.objects.filter(screening_id__in=screening_ids)
            .values('screening_id')
            .annotate(cnt=Count('id'))
        )
    }

    result: dict[str, dict[str, Any]] = {}
    for s in screenings:
        ocr = latest_ocr_by_doc.get(s.document_id)
        fmap = fields_by_ocr.get(ocr.id, {}) if ocr else {}
        subject_name = (
            fmap.get('full_name')
            or ' '.join(p for p in (fmap.get('given_names', ''), fmap.get('surname', '')) if p).strip()
            or ''
        )
        raw_doc_num = (
            (s.document.document_number if s.document else '')
            or fmap.get('document_number')
            or fmap.get('passport_number')
            or fmap.get('visa_number')
            or fmap.get('aadhaar_number')
            or fmap.get('id_number')
            or fmap.get('license_number')
            or fmap.get('licence_number')
            or ''
        )
        effective_doc_type = (
            (ocr.document_subtype or ocr.detected_document_type)
            if (ocr and ocr.detected_document_type and ocr.detected_document_type != 'OTHER')
            else (s.document.document_type if s.document else 'OTHER')
        )

        # Photo priority: 1. Submitted selfie -> 2. Detected document portrait -> 3. None (neutral placeholder)
        selfie_fv = selfie_fv_by_scr.get(s.id)
        latest_fv = latest_fv_by_scr.get(s.id)
        if selfie_fv is not None:
            photo_source = 'SELFIE'
            photo_url = f'/api/screenings/{s.id}/photo/'
        elif s.document_id in portrait_doc_ids:
            photo_source = 'DOCUMENT_PORTRAIT'
            photo_url = f'/api/screenings/{s.id}/photo/'
        else:
            photo_source = 'NONE'
            photo_url = None

        risk = latest_risk_by_scr.get(s.id)
        if risk is None:
            risk_calc_status = 'NOT_CALCULATED'
            risk_cls = 'NOT_CALCULATED'
            risk_idx = None
            risk_ver = None
            risk_sv = ''
            risk_cov = 0.0
            case_decision = 'PENDING'
        else:
            risk_idx = float(risk.risk_index) if risk.risk_index is not None else None
            risk_cls = risk.risk_classification
            risk_ver = risk.version
            risk_sv = risk.scoring_version
            risk_cov = float(risk.evidence_coverage)
            case_decision = risk.officer_review_decision or 'PENDING'
            if risk.scoring_version != SCORING_VERSION:
                risk_calc_status = 'STALE_OUTDATED_METHODOLOGY'
            else:
                mod_ts = [
                    ocr.created_at if ocr else None,
                    latest_val_ts_by_doc.get(s.document_id),
                    latest_fa_ts_by_doc.get(s.document_id),
                    latest_ai_ts_by_doc.get(s.document_id),
                    (latest_fv.updated_at or latest_fv.created_at) if latest_fv else None,
                ]
                newest = max((t for t in mod_ts if t is not None), default=None)
                if newest is not None and newest > risk.created_at:
                    risk_calc_status = 'STALE_EVIDENCE_UPDATED'
                elif risk.assessment_status == 'INSUFFICIENT_EVIDENCE':
                    risk_calc_status = 'INSUFFICIENT_EVIDENCE'
                else:
                    risk_calc_status = 'CALCULATED'

        result[str(s.id)] = {
            'subject_name': subject_name,
            'masked_document_number': mask_identifier(raw_doc_num) if raw_doc_num else '',
            'effective_document_type': effective_doc_type,
            'nationality': fmap.get('nationality', ''),
            'date_of_birth': fmap.get('date_of_birth', ''),
            'sex': fmap.get('sex') or fmap.get('gender') or '',
            'expiry_date': fmap.get('expiry_date', ''),
            'photo_source': photo_source,
            'photo_url': photo_url,
            'selfie_available': selfie_fv is not None,
            'risk_index': risk_idx,
            'risk_classification': risk_cls,
            'risk_assessment_status': risk_calc_status,
            'risk_version': risk_ver,
            'risk_scoring_version': risk_sv,
            'evidence_coverage': risk_cov,
            'officer_decision': case_decision,
            'biometric_decision': latest_fv.officer_review_decision if latest_fv else 'NOT_STARTED',
            'watchlist_match_count': wl_counts.get(s.id, 0),
        }
    return result


def _resize_to_thumbnail(raw_bytes: bytes, max_dim: int = 280) -> tuple[bytes, str]:
    with Image.open(io.BytesIO(raw_bytes)) as img:
        oriented = ImageOps.exif_transpose(img).convert('RGB')
        oriented.thumbnail((max_dim, max_dim), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        oriented.save(out, format='JPEG', quality=86)
        return out.getvalue(), 'image/jpeg'


def _crop_document_portrait_bytes(screening: Screening, *, thumbnail: bool = True) -> tuple[bytes, str] | None:
    """Extract the genuinely detected portrait region crop from the private document (no alteration to original)."""
    finding = (
        ForensicFinding.objects.filter(
            analysis__document=screening.document,
            analysis__user=screening.user,
            detection_type=ForensicDetectionType.PORTRAIT,
            bounding_box__isnull=False,
        )
        .select_related('analysis')
        .order_by('-analysis__version', '-created_at')
        .first()
    )
    if finding is None or not isinstance(finding.bounding_box, dict):
        return None
    box = finding.bounding_box
    doc = screening.document
    try:
        with private_document_storage.open_file(doc.file_path) as fh:
            raw = fh.read()
        if doc.mime_type == 'application/pdf':
            page_num = max(1, int(box.get('page') or 1))
            with pymupdf.open(stream=raw, filetype='pdf') as pdf_doc:
                pix = pdf_doc[min(page_num, pdf_doc.page_count) - 1].get_pixmap(dpi=150, alpha=False)
                pil_img = Image.frombytes('RGB', [pix.width, pix.height], pix.samples)
        else:
            with Image.open(io.BytesIO(raw)) as src:
                pil_img = ImageOps.exif_transpose(src).convert('RGB')
    except Exception:
        return None

    w, h = pil_img.size
    if all(k in box for k in ('nx1', 'ny1', 'nx2', 'ny2')):
        x1 = int(float(box['nx1']) * w)
        y1 = int(float(box['ny1']) * h)
        x2 = int(float(box['nx2']) * w)
        y2 = int(float(box['ny2']) * h)
    elif all(k in box for k in ('x1', 'y1', 'x2', 'y2')):
        bw = float(box.get('image_width') or w)
        bh = float(box.get('image_height') or h)
        sx, sy = w / max(1.0, bw), h / max(1.0, bh)
        x1, y1 = int(float(box['x1']) * sx), int(float(box['y1']) * sy)
        x2, y2 = int(float(box['x2']) * sx), int(float(box['y2']) * sy)
    else:
        return None

    # Add modest padding preserving original portrait aspect
    pad_x = max(8, int((x2 - x1) * 0.14))
    pad_y = max(8, int((y2 - y1) * 0.14))
    cx1, cy1 = max(0, x1 - pad_x), max(0, y1 - pad_y)
    cx2, cy2 = min(w, x2 + pad_x), min(h, y2 + pad_y)
    if cx2 - cx1 < 20 or cy2 - cy1 < 20:
        return None
    crop = pil_img.crop((cx1, cy1, cx2, cy2))
    if thumbnail:
        crop.thumbnail((280, 280), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    crop.save(out, format='JPEG', quality=88)
    return out.getvalue(), 'image/jpeg'


def load_screening_person_photo(screening: Screening, *, thumbnail: bool = True) -> tuple[bytes, str, str] | None:
    """Resolve the screening's person photograph strictly with ownership isolation.

    Priority:
      1. Submitted selfie from the screening's latest FaceVerification with a stored private selfie.
      2. Detected portrait crop from the screening's own document.
      3. None (caller returns 404 so UI renders neutral placeholder).
    """
    fv = (
        FaceVerification.objects.filter(screening=screening, user=screening.user)
        .exclude(selfie_storage_path='')
        .order_by('-version', '-created_at')
        .first()
    )
    if fv is not None and _selfie_file_exists(fv.selfie_storage_path):
        try:
            with open_private_selfie(fv.selfie_storage_path) as fh:
                raw = fh.read()
            if thumbnail:
                data, mime = _resize_to_thumbnail(raw, max_dim=280)
                return data, mime, 'SELFIE'
            ext = Path(fv.selfie_storage_path).suffix.lower()
            mime = 'image/png' if ext == '.png' else ('image/webp' if ext == '.webp' else 'image/jpeg')
            return raw, mime, 'SELFIE'
        except Exception:
            pass

    crop = _crop_document_portrait_bytes(screening, thumbnail=thumbnail)
    if crop is not None:
        return crop[0], crop[1], 'DOCUMENT_PORTRAIT'
    return None
