"""Explainable, rule-driven recommendation generator for Phase 6/7 risk assessments."""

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
) -> tuple[str, str, str, list[str]]:
    """Return (recommendation_code, recommendation_explanation, assessment_explanation, triggers)."""
    if assessment_status == 'INSUFFICIENT_EVIDENCE' or risk_index is None:
        return (
            'INSUFFICIENT EVIDENCE — FURTHER VERIFICATION REQUIRED',
            (
                'No screening module produced usable risk evidence yet. Complete OCR extraction, '
                'document validation, forensic analysis, and face verification before reviewing risk.'
            ),
            (
                'Composite risk index cannot be computed because no eligible screening modules '
                'have usable evidence. Missing modules are never assigned a score of zero.'
            ),
            ['RULE_INSUFFICIENT_EVIDENCE: Zero eligible screening modules with usable evidence.'],
        )

    forensic_triggers = [
        f for f in findings
        if f['source_module'] == 'FORENSICS'
        and (
            f['severity'] in ('HIGH', 'CRITICAL')
            or bool((f.get('metadata') or {}).get('mandatory_forensic_review'))
            or str(f.get('dedup_key') or '').endswith(':POTENTIAL_ANOMALY')
        )
    ]
    high_bio = [
        f for f in findings
        if f['source_module'] == 'BIOMETRICS' and f['severity'] in ('HIGH', 'CRITICAL')
    ]
    high_val_or_ocr = [
        f for f in findings
        if f['source_module'] in ('VALIDATION', 'OCR') and f['severity'] in ('HIGH', 'CRITICAL')
    ]
    bio_comp = next((c for c in components if c['component'] == 'BIOMETRICS'), None)
    bio_incomplete = (
        bio_comp is None
        or not bio_comp['eligible']
        or bio_comp.get('coverage_state') == 'partial'
    )

    triggers: list[str] = []
    if risk_classification == 'CRITICAL' or (forensic_triggers and (high_bio or high_val_or_ocr)):
        rec = 'SECONDARY INSPECTION REQUIRED'
        rec_expl = (
            'Multiple or severe cross-module risk indicators were detected. Refer this screening '
            'case for secondary human inspection and corroborating identity checks.'
        )
        if risk_classification == 'CRITICAL':
            triggers.append(
                f'RULE_CRITICAL_BAND: Composite risk index {risk_index:.2f}/100 falls in CRITICAL band (70–100).'
            )
        for f in (forensic_triggers + high_bio + high_val_or_ocr)[:5]:
            ref = f.get('evidence_reference') or f.get('dedup_key') or 'n/a'
            triggers.append(
                f"RULE_CROSS_MODULE_ESCALATION | {f['source_module']}: {f['title']} ({f['severity']}) [Ref: {ref}]"
            )
    elif forensic_triggers:
        rec = 'FORENSIC REVIEW REQUIRED'
        rec_expl = (
            f'Although the numerical risk index is {risk_index:.2f}/100 ({risk_classification}), '
            'mandatory forensic review was triggered by potential manipulation evidence. Inspect '
            'evidence overlays and physical-damage context alongside the original document.'
            if risk_classification == 'LOW'
            else (
                'Forensic tampering indicators triggered mandatory specialist review. Inspect '
                'evidence overlays and physical-damage context alongside the original document.'
            )
        )
        for f in forensic_triggers[:5]:
            ref = f.get('evidence_reference') or f.get('dedup_key') or 'n/a'
            cal_note = ', uncalibrated AI localization' if (f.get('metadata') or {}).get('calibrated') is False else ''
            override_note = (
                f' — mandatory despite {risk_classification} ({risk_index:.2f}/100) numerical risk score.'
                if risk_classification == 'LOW'
                else '.'
            )
            triggers.append(
                f"RULE_MANDATORY_FORENSIC_REVIEW | {f['source_module']}: {f['title']} "
                f"({f['severity']}{cal_note}) [Ref: {ref}]{override_note}"
            )
    elif high_bio:
        rec = 'BIOMETRIC REVIEW REQUIRED'
        rec_expl = (
            'Biometric comparison raised a mismatch or passive anti-spoofing warning. Conduct '
            'in-person or supervised camera verification.'
        )
        for f in high_bio[:5]:
            ref = f.get('evidence_reference') or f.get('dedup_key') or 'n/a'
            triggers.append(f"RULE_BIOMETRIC_ALERT | BIOMETRICS: {f['title']} ({f['severity']}) [Ref: {ref}]")
    elif high_val_or_ocr or risk_classification == 'HIGH':
        rec = 'ADDITIONAL DOCUMENT REVIEW'
        rec_expl = (
            'Document validation or OCR consistency checks identified elevated risk indicators. '
            'Verify original fields, dates, and MRZ text manually.'
        )
        if risk_classification == 'HIGH':
            triggers.append(f'RULE_HIGH_BAND: Composite risk index {risk_index:.2f}/100 falls in HIGH band (40–69).')
        for f in high_val_or_ocr[:5]:
            ref = f.get('evidence_reference') or f.get('dedup_key') or 'n/a'
            triggers.append(f"RULE_DOCUMENT_ALERT | {f['source_module']}: {f['title']} ({f['severity']}) [Ref: {ref}]")
    elif risk_classification == 'MODERATE':
        rec = 'ADDITIONAL DOCUMENT REVIEW'
        rec_expl = (
            'Available evidence shows moderate risk indicators. Review contributing findings '
            'and complete any remaining checks before issuing an administrative decision.'
        )
        triggers.append(f'RULE_MODERATE_BAND: Composite risk index {risk_index:.2f}/100 falls in MODERATE band (20–39).')
        for f in findings[:4]:
            ref = f.get('evidence_reference') or f.get('dedup_key') or 'n/a'
            triggers.append(f"{f['source_module']}: {f['title']} ({f['severity']}) [Ref: {ref}]")
    elif assessment_status == 'PARTIAL_ASSESSMENT' or bio_incomplete:
        rec = 'BIOMETRIC REVIEW REQUIRED' if bio_incomplete else 'ADDITIONAL DOCUMENT REVIEW'
        rec_expl = (
            'Numerical risk is low among completed checks, but one or more modules are incomplete '
            'or have unverified liveness. Officer verification is recommended.'
        )
        for c in components:
            if not c['eligible']:
                triggers.append(f"RULE_INCOMPLETE_EVIDENCE | {c['label']}: {c['evidence_status']}")
            elif c.get('coverage_state') == 'partial':
                why_list = c.get('why_partial') or []
                detail = '; '.join(why_list) if why_list else 'partially evaluated'
                triggers.append(f"RULE_PARTIAL_EVIDENCE | {c['label']}: {detail}")
    else:
        rec = 'STANDARD REVIEW'
        rec_expl = (
            'All evaluated modules completed with low risk contributions and no mandatory review '
            'triggers. Proceed with standard officer verification and documentation.'
        )
        triggers.append('No mandatory review triggers activated across evaluated modules.')

    eligible_names = [c['label'] for c in components if c['eligible']]
    missing_names = [c['label'] for c in components if not c['eligible']]
    expl = (
        f'Composite risk index is {risk_index:.2f}/100 ({risk_classification}) based on '
        f'{evidence_coverage:.1f}% weighted evidence coverage across eligible module(s): '
        f"{', '.join(eligible_names)}."
    )
    if missing_names:
        expl += f" Unavailable/excluded module(s): {', '.join(missing_names)}."
    if findings:
        expl += f' {len(findings)} deduplicated finding(s) contributed to this assessment.'
    else:
        expl += ' No positive risk-contributing findings were triggered by the evaluated modules.'

    return rec, rec_expl, expl, triggers
