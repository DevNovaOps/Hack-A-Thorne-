"""Authenticated, ownership-enforced APIs for Screening Reports, Enterprise PDF & JSON Export."""

from __future__ import annotations

import hashlib
import json

from django.db import models, transaction
from django.http import HttpResponse
from django.utils.dateparse import parse_datetime
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.forensics.models import AIForensicAnalysis, ForensicAnalysis
from apps.forensics.services.evidence import _safe_resolve
from apps.risk_assessment.models import RiskAssessment
from apps.screenings.models import Screening
from common.responses import success_response

from .models import ReportFormat, ScreeningReportRecord
from .serializers import ScreeningReportRecordSerializer
from .services.masking import safe_filename_token
from .services.pdf_generator import generate_screening_report_pdf
from .services.report_builder import build_screening_report


def _load_forensic_thumbnails(screening: Screening, user) -> list[dict]:
    """Load private forensic overlay thumbnails in memory for PDF embedding (never exposes paths)."""
    thumbnails: list[dict] = []
    fa = (
        ForensicAnalysis.objects.filter(document=screening.document, user=user)
        .order_by('-version', '-created_at')
        .first()
    )
    if fa and isinstance(fa.evidence_paths, dict):
        labels = [
            ('ela_heatmap', 'Error Level Analysis (ELA)'),
            ('integrity_heatmap', 'Image Integrity & Noise Map'),
            ('copy_move_overlay', 'Copy-Move Evidence Map'),
            ('text_overlay', 'Text-Region Overlay'),
            ('portrait_overlay', 'Portrait Localization Overlay'),
            ('stamp_overlay', 'Stamp & Ink Overlay'),
        ]
        for key, title in labels:
            rel = fa.evidence_paths.get(key)
            if not rel:
                continue
            try:
                p = _safe_resolve(rel)
                if p.is_file():
                    thumbnails.append({'label': title, 'bytes': p.read_bytes()})
            except Exception:
                continue
            if len(thumbnails) >= 2:
                break

    ai_fa = (
        AIForensicAnalysis.objects.filter(document=screening.document, user=user, status='COMPLETED')
        .order_by('-created_at')
        .first()
    )
    if ai_fa and ai_fa.localization_artifact_path:
        try:
            p = _safe_resolve(ai_fa.localization_artifact_path)
            if p.is_file():
                thumbnails.append({
                    'label': f'{ai_fa.model_name} Manipulation Heatmap (p{ai_fa.page_num}, uncalibrated)',
                    'bytes': p.read_bytes(),
                })
        except Exception:
            pass
    if ai_fa and ai_fa.reliability_artifact_path and len(thumbnails) < 4:
        try:
            p = _safe_resolve(ai_fa.reliability_artifact_path)
            if p.is_file():
                thumbnails.append({
                    'label': f'{ai_fa.model_name} Reliability Map (p{ai_fa.page_num})',
                    'bytes': p.read_bytes(),
                })
        except Exception:
            pass
    return thumbnails[:4]


def _get_owned_screening(screening_id, user) -> Screening:
    try:
        screening = Screening.objects.select_related('document', 'user').get(pk=screening_id)
    except (Screening.DoesNotExist, ValueError) as exc:
        raise NotFound('Screening case not found.') from exc
    if screening.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this screening case.')
    return screening


def _get_owned_report_record(record_id, user) -> ScreeningReportRecord:
    try:
        rec = ScreeningReportRecord.objects.select_related('screening', 'document', 'user', 'risk_assessment').get(pk=record_id)
    except (ScreeningReportRecord.DoesNotExist, ValueError) as exc:
        raise NotFound('Report record not found.') from exc
    if rec.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this report record.')
    return rec


def _create_report_record(screening: Screening, user, report_format: str, risk: RiskAssessment | None) -> ScreeningReportRecord:
    with transaction.atomic():
        locked = Screening.objects.select_for_update().get(pk=screening.pk)
        last_ver = (
            ScreeningReportRecord.objects.filter(screening=locked).aggregate(m=models.Max('version'))['m'] or 0
        )
        return ScreeningReportRecord.objects.create(
            screening=locked,
            document=locked.document,
            user=user,
            risk_assessment=risk,
            version=last_ver + 1,
            report_format=report_format,
            risk_assessment_version=risk.version if risk else None,
            risk_index=risk.risk_index if risk else None,
            risk_classification=risk.risk_classification if risk else 'INSUFFICIENT_EVIDENCE',
            assessment_status=risk.assessment_status if risk else 'NOT_STARTED',
            evidence_coverage=risk.evidence_coverage if risk else 0,
            scoring_version=risk.scoring_version if risk else '',
        )


def _stream_pdf_response(
    report_dict: dict,
    case_number: str,
    *,
    report_version: int = 1,
    report_id: str = '',
    forensic_thumbnails: list[dict] | None = None,
    record: ScreeningReportRecord | None = None,
) -> HttpResponse:
    pdf_bytes = generate_screening_report_pdf(report_dict, forensic_thumbnails=forensic_thumbnails)
    sha256_hex = hashlib.sha256(pdf_bytes).hexdigest()
    if record is not None:
        src_dt = parse_datetime((report_dict.get('metadata') or {}).get('source_updated_at') or '')
        record.pdf_sha256 = sha256_hex
        record.source_updated_at = src_dt
        record.save(update_fields=['pdf_sha256', 'source_updated_at'])

    safe_case = safe_filename_token(case_number, 'SCREENING')
    filename = f'VeriShield_Screening_Report_{safe_case}_v{report_version}.pdf'
    resp = HttpResponse(pdf_bytes, content_type='application/pdf')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    resp['Content-Length'] = str(len(pdf_bytes))
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Cache-Control'] = 'private, no-store'
    resp['X-Report-SHA256'] = sha256_hex
    resp['X-Report-Version'] = str(report_version)
    if report_id:
        resp['X-Report-ID'] = report_id
    resp['Access-Control-Expose-Headers'] = 'Content-Disposition, X-Report-SHA256, X-Report-Version, X-Report-ID'
    return resp


def _stream_json_response(
    report_dict: dict,
    case_number: str,
    *,
    report_version: int = 1,
    report_id: str = '',
    record: ScreeningReportRecord | None = None,
) -> HttpResponse:
    payload = json.dumps(report_dict, indent=2, ensure_ascii=False).encode('utf-8')
    sha256_hex = hashlib.sha256(payload).hexdigest()
    if record is not None:
        src_dt = parse_datetime((report_dict.get('metadata') or {}).get('source_updated_at') or '')
        record.pdf_sha256 = sha256_hex
        record.source_updated_at = src_dt
        record.save(update_fields=['pdf_sha256', 'source_updated_at'])

    safe_case = safe_filename_token(case_number, 'SCREENING')
    filename = f'VeriShield_Screening_Report_{safe_case}_v{report_version}.json'
    resp = HttpResponse(payload, content_type='application/json; charset=utf-8')
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    resp['Content-Length'] = str(len(payload))
    resp['X-Content-Type-Options'] = 'nosniff'
    resp['Cache-Control'] = 'private, no-store'
    resp['X-Report-SHA256'] = sha256_hex
    resp['X-Report-Version'] = str(report_version)
    if report_id:
        resp['X-Report-ID'] = report_id
    resp['Access-Control-Expose-Headers'] = 'Content-Disposition, X-Report-SHA256, X-Report-Version, X-Report-ID'
    return resp


class ScreeningReportView(APIView):
    """Return the unified persisted screening report JSON for the web UI."""

    permission_classes = [IsAuthenticated]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        history = list(
            ScreeningReportRecord.objects.filter(screening=screening)
            .order_by('-version', '-created_at')[:20]
        )
        latest_ver = history[0].version if history else 1
        report_dict = build_screening_report(
            screening,
            report_version=latest_ver,
        )
        return success_response(
            data={
                'report': report_dict,
                'history': ScreeningReportRecordSerializer(history, many=True).data,
            },
            message='Screening report retrieved successfully',
        )


class ScreeningReportPDFView(APIView):
    """Generate and stream an enterprise server-side PDF report from persisted screening evidence."""

    permission_classes = [IsAuthenticated]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        latest_risk = (
            RiskAssessment.objects.filter(screening=screening, user=request.user)
            .order_by('-version', '-created_at')
            .first()
        )
        rec = _create_report_record(screening, request.user, ReportFormat.PDF, latest_risk)
        report_dict = build_screening_report(
            screening,
            report_id=rec.report_id,
            report_version=rec.version,
            risk_assessment_override=latest_risk,
        )
        thumbs = _load_forensic_thumbnails(screening, request.user)
        resp = _stream_pdf_response(
            report_dict,
            screening.case_number,
            report_version=rec.version,
            report_id=rec.report_id,
            forensic_thumbnails=thumbs,
            record=rec,
        )
        audit_meta = {
            'screening_id': str(screening.id),
            'report_id': rec.report_id,
            'report_version': rec.version,
            'report_format': 'PDF',
            'risk_assessment_version': rec.risk_assessment_version,
            'pdf_sha256': rec.pdf_sha256,
        }
        record_audit_event(
            AuditEventType.REPORT_GENERATED,
            user=request.user,
            entity_type='screening_report',
            entity_id=str(rec.id),
            request=request,
            metadata=audit_meta,
        )
        record_audit_event(
            AuditEventType.REPORT_PDF_DOWNLOADED,
            user=request.user,
            entity_type='screening_report',
            entity_id=str(rec.id),
            request=request,
            metadata=audit_meta,
        )
        return resp


class ScreeningReportJSONExportView(APIView):
    """Export the structured, masked JSON report matching the web & PDF outputs."""

    permission_classes = [IsAuthenticated]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        latest_risk = (
            RiskAssessment.objects.filter(screening=screening, user=request.user)
            .order_by('-version', '-created_at')
            .first()
        )
        rec = _create_report_record(screening, request.user, ReportFormat.JSON, latest_risk)
        report_dict = build_screening_report(
            screening,
            report_id=rec.report_id,
            report_version=rec.version,
            risk_assessment_override=latest_risk,
        )
        resp = _stream_json_response(
            report_dict,
            screening.case_number,
            report_version=rec.version,
            report_id=rec.report_id,
            record=rec,
        )
        audit_meta = {
            'screening_id': str(screening.id),
            'report_id': rec.report_id,
            'report_version': rec.version,
            'report_format': 'JSON',
            'risk_assessment_version': rec.risk_assessment_version,
            'sha256': rec.pdf_sha256,
        }
        record_audit_event(
            AuditEventType.REPORT_GENERATED,
            user=request.user,
            entity_type='screening_report',
            entity_id=str(rec.id),
            request=request,
            metadata=audit_meta,
        )
        record_audit_event(
            AuditEventType.REPORT_JSON_EXPORTED,
            user=request.user,
            entity_type='screening_report',
            entity_id=str(rec.id),
            request=request,
            metadata=audit_meta,
        )
        return resp


class ScreeningReportHistoryView(APIView):
    """List previously generated/exported report versions for an owned screening case."""

    permission_classes = [IsAuthenticated]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        qs = ScreeningReportRecord.objects.filter(screening=screening).order_by('-version', '-created_at')[:30]
        return success_response(
            data={'history': ScreeningReportRecordSerializer(qs, many=True).data},
            message='Report history retrieved successfully',
        )


class ScreeningReportDownloadByRecordView(APIView):
    """Re-download a previously generated report using its exact linked risk assessment version."""

    permission_classes = [IsAuthenticated]

    def get(self, request, report_record_id):
        rec = _get_owned_report_record(report_record_id, request.user)
        report_dict = build_screening_report(
            rec.screening,
            report_id=rec.report_id,
            report_version=rec.version,
            risk_assessment_override=rec.risk_assessment,
        )
        if rec.report_format == ReportFormat.JSON:
            record_audit_event(
                AuditEventType.REPORT_JSON_EXPORTED,
                user=request.user,
                entity_type='screening_report',
                entity_id=str(rec.id),
                request=request,
                metadata={'report_id': rec.report_id, 'report_version': rec.version, 'redownload': True},
            )
            return _stream_json_response(
                report_dict,
                rec.screening.case_number,
                report_version=rec.version,
                report_id=rec.report_id,
            )
        thumbs = _load_forensic_thumbnails(rec.screening, request.user)
        record_audit_event(
            AuditEventType.REPORT_PDF_DOWNLOADED,
            user=request.user,
            entity_type='screening_report',
            entity_id=str(rec.id),
            request=request,
            metadata={'report_id': rec.report_id, 'report_version': rec.version, 'redownload': True},
        )
        return _stream_pdf_response(
            report_dict,
            rec.screening.case_number,
            report_version=rec.version,
            report_id=rec.report_id,
            forensic_thumbnails=thumbs,
        )
