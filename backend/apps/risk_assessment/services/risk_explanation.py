"""Explainable, rule-driven recommendation generator for Phase 6 risk assessments."""

from __future__ import annotations

from typing import Any


def generate_recommendation_and_explanation(
    *,
    risk_index: float | None,
    risk_classification: str,
    assessment_status: str,
    evidence_coverage: float,
    components: list[dict[str, Any]],
    findings: list[dict[str, Any]],
) -> tuple[str, str, str]:
    """Return (recommendation_code, recommendation_explanation, assessment_explanation)."""
    if assessment_status == 'INSUFFICIENT_EVIDENCE' or risk_index is None:
        return (
            'INSUFFICIENT EVIDENCE — RUN PENDING MODULES',
            (
                'No screening module produced usable risk evidence yet. Complete OCR extraction, '
                'document validation, forensic analysis, and face verification before reviewing risk.'
            ),
            (
                'Composite risk index cannot be computed because no eligible screening modules '
                'have usable evidence. Missing modules are never assigned a score of zero.'
            ),
        )

    high_forensic = any(
        f['source_module'] == 'FORENSICS' and f['severity'] in ('HIGH', 'CRITICAL')
        for f in findings
    )
    high_bio = any(
        f['source_module'] == 'BIOMETRICS' and f['severity'] in ('HIGH', 'CRITICAL')
        for f in findings
    )
    high_val_or_ocr = any(
        f['source_module'] in ('VALIDATION', 'OCR') and f['severity'] in ('HIGH', 'CRITICAL')
        for f in findings
    )
    bio_comp = next((c for c in components if c['component'] == 'BIOMETRICS'), None)
    bio_unverified = bio_comp is None or not bio_comp['eligible'] or bio_comp['evidence_status'] == 'PARTIAL'

    if risk_classification == 'CRITICAL' or (high_forensic and (high_bio or high_val_or_ocr)):
        rec = 'ESCALATE FOR SECONDARY INSPECTION'
        rec_expl = (
            'Multiple or severe cross-module risk indicators were detected. Refer this screening '
            'case for secondary human inspection and corroborating identity checks.'
        )
    elif high_forensic:
        rec = 'FORENSIC REVIEW REQUIRED'
        rec_expl = (
            'Elevated forensic tampering indicators were observed. Inspect evidence overlays and '
            'physical-damage context alongside the original document.'
        )
    elif high_bio:
        rec = 'MANUAL BIOMETRIC REVIEW'
        rec_expl = (
            'Biometric comparison raised a mismatch or passive anti-spoofing warning. Conduct '
            'in-person or supervised camera verification.'
        )
    elif high_val_or_ocr or risk_classification == 'HIGH':
        rec = 'ENHANCED DOCUMENT REVIEW'
        rec_expl = (
            'Document validation or OCR consistency checks identified elevated risk indicators. '
            'Verify original fields, dates, and MRZ text manually.'
        )
    elif assessment_status == 'PARTIAL_ASSESSMENT' or risk_classification == 'MODERATE':
        rec = 'ENHANCED DOCUMENT REVIEW' if risk_classification == 'MODERATE' else 'MANUAL BIOMETRIC REVIEW'
        if not bio_unverified and risk_classification != 'MODERATE':
            rec = 'ROUTINE REVIEW'
        rec_expl = (
            'Available evidence shows moderate indicators or partial module coverage. Complete any '
            'missing checks and confirm findings manually before issuing an administrative decision.'
        )
    else:
        rec = 'ROUTINE REVIEW'
        rec_expl = (
            'Evaluated modules showed low risk contributions with no severe indicators. Proceed '
            'with standard officer verification and documentation.'
        )

    eligible_names = [c['label'] for c in components if c['eligible']]
    missing_names = [c['label'] for c in components if not c['eligible']]
    expl = (
        f'Composite risk index is {risk_index:.2f}/100 ({risk_classification}) based on '
        f'{evidence_coverage:.1f}% evidence coverage across eligible module(s): '
        f"{', '.join(eligible_names)}."
    )
    if missing_names:
        expl += f" Unavailable/excluded module(s): {', '.join(missing_names)}."
    if findings:
        expl += f' {len(findings)} risk finding(s) contributed to this assessment.'
    else:
        expl += ' No positive risk-contributing findings were triggered by the evaluated modules.'

    return rec, rec_expl, expl
