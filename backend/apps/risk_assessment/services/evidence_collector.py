"""Evidence collector aggregating real persisted Phase 3–5 records for a screening case.

Privacy safeguards:
  - Strictly scoped to the authenticated owner's screening & document.
  - Never loads raw facial embeddings or private image bytes.
  - Never exposes full sensitive identity numbers unnecessarily.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db.models import Max

from apps.face_verification.models import FaceVerification
from apps.forensics.models import AIForensicAnalysis, ForensicAnalysis
from apps.ocr.models import ExtractedField, OCRJob, OCRResult
from apps.screenings.models import Screening
from apps.validation.models import DocumentValidationResult


@dataclass
class ScreeningEvidenceBundle:
    screening: Screening
    ocr_job: OCRJob | None
    ocr_result: OCRResult | None
    ocr_fields: list[ExtractedField]
    validation_version: int | None
    validation_results: list[DocumentValidationResult]
    forensic_analysis: ForensicAnalysis | None
    forensic_findings: list[Any]
    ai_forensic_analysis: AIForensicAnalysis | None
    face_verification: FaceVerification | None

    def source_references(self) -> dict[str, Any]:
        return {
            'screening_id': str(self.screening.id),
            'document_id': str(self.screening.document_id),
            'ocr_job_id': str(self.ocr_job.id) if self.ocr_job else None,
            'ocr_result_id': str(self.ocr_result.id) if self.ocr_result else None,
            'validation_version': self.validation_version,
            'validation_finding_count': len(self.validation_results),
            'forensic_analysis_id': str(self.forensic_analysis.id) if self.forensic_analysis else None,
            'ai_forensic_analysis_id': str(self.ai_forensic_analysis.id) if self.ai_forensic_analysis else None,
            'face_verification_id': str(self.face_verification.id) if self.face_verification else None,
        }


def collect_screening_evidence(screening: Screening) -> ScreeningEvidenceBundle:
    """Gather the latest persisted evidence across Phases 3, 4, and 5 for a screening case."""
    doc = screening.document
    owner = screening.user

    # Phase 3: Latest OCR job & result
    ocr_job = (
        OCRJob.objects.filter(document=doc, user=owner)
        .order_by('-version', '-created_at')
        .first()
    )
    ocr_result = (
        OCRResult.objects.filter(document=doc, job__user=owner)
        .select_related('job')
        .order_by('-created_at')
        .first()
    )
    ocr_fields = (
        list(ExtractedField.objects.filter(ocr_result=ocr_result))
        if ocr_result is not None
        else []
    )

    # Phase 3: Latest validation rule batch
    val_qs = DocumentValidationResult.objects.filter(document=doc, user=owner)
    max_val_ver = val_qs.aggregate(m=Max('version')).get('m')
    validation_results = (
        list(val_qs.filter(version=max_val_ver).order_by('created_at'))
        if max_val_ver
        else []
    )

    # Phase 4: Latest traditional forensic analysis & findings
    forensic_analysis = (
        ForensicAnalysis.objects.filter(document=doc, user=owner)
        .prefetch_related('findings')
        .order_by('-version', '-created_at')
        .first()
    )
    forensic_findings = (
        list(forensic_analysis.findings.all())
        if forensic_analysis is not None
        else []
    )

    # Phase 4: Latest independent AI forensic analysis (e.g. TruFor)
    ai_forensic_analysis = (
        AIForensicAnalysis.objects.filter(document=doc, user=owner)
        .order_by('-created_at')
        .first()
    )

    # Phase 5: Latest face verification record (no raw embeddings exist in DB)
    face_verification = (
        FaceVerification.objects.filter(screening=screening, user=owner)
        .select_related('reviewed_by')
        .order_by('-version', '-created_at')
        .first()
    )

    return ScreeningEvidenceBundle(
        screening=screening,
        ocr_job=ocr_job,
        ocr_result=ocr_result,
        ocr_fields=ocr_fields,
        validation_version=max_val_ver,
        validation_results=validation_results,
        forensic_analysis=forensic_analysis,
        forensic_findings=forensic_findings,
        ai_forensic_analysis=ai_forensic_analysis,
        face_verification=face_verification,
    )
