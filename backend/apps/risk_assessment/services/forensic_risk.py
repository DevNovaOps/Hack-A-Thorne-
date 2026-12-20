"""Forensic tampering & AI manipulation risk scorer (provisional weight: 35%).

Strict forensic honesty safeguards:
  - Physical damage (creases, folds, tears, stains, glare) is tracked as image-quality
    context / review limitation — NEVER automatically penalized as digital tampering.
  - Missing metadata is treated as UNKNOWN / non-suspicious (0 penalty).
  - Raw TruFor score is NEVER used directly as a fraud probability.
"""

from __future__ import annotations

from typing import Any

from apps.forensics.models import (
    AIForensicAssessment,
    AIForensicStatus,
    ForensicAnalysisStatus,
    ForensicFindingStatus,
    ForensicSeverity,
)

from .configuration import COMPONENT_WEIGHTS, SOURCE_ROUTES
from .evidence_collector import ScreeningEvidenceBundle

_HIGH_DIGITAL_TYPES = {'COPY_MOVE', 'ELA', 'IMAGE_INTEGRITY', 'TEXT_REGION', 'PORTRAIT'}


def score_forensic_risk(bundle: ScreeningEvidenceBundle) -> dict[str, Any]:
    """Derive explainable forensic tampering risk from traditional + AI forensic analyses."""
    weight = COMPONENT_WEIGHTS['FORENSICS']
    fa = bundle.forensic_analysis
    ai_fa = bundle.ai_forensic_analysis

    trad_ready = fa is not None and fa.status not in (
        ForensicAnalysisStatus.PENDING,
        ForensicAnalysisStatus.PROCESSING,
        ForensicAnalysisStatus.ANALYSIS_FAILED,
    )
    ai_ready = ai_fa is not None and ai_fa.status == AIForensicStatus.COMPLETED

    if fa is None and ai_fa is None:
        return {
            'component': 'FORENSICS',
            'label': 'Forensic Tampering Analysis',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'NOT_RUN',
            'coverage_state': 'not_run',
            'source_record_ids': [],
            'findings': [],
            'explanation': 'Forensic tampering analysis has not been executed yet.',
            'limitations': ['No traditional or AI forensic analyses stored for this document.'],
        }

    if not trad_ready and not ai_ready:
        failed = (fa is not None and fa.status == ForensicAnalysisStatus.ANALYSIS_FAILED) or (
            ai_fa is not None and ai_fa.status == AIForensicStatus.ANALYSIS_FAILED
        )
        src_ids = [str(x.id) for x in (fa, ai_fa) if x is not None]
        return {
            'component': 'FORENSICS',
            'label': 'Forensic Tampering Analysis',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'PROCESSING_FAILED' if failed else 'NOT_AVAILABLE',
            'coverage_state': 'failed' if failed else 'unavailable',
            'source_record_ids': src_ids,
            'findings': [],
            'explanation': (
                'Forensic analysis failed before producing usable findings.'
                if failed
                else 'Forensic analysis models or formats were unavailable for this document.'
            ),
            'limitations': ['No usable forensic findings available; do not interpret as clean.'],
        }

    raw_score = 0.0
    findings: list[dict[str, Any]] = []
    limitations: list[str] = []
    source_ids: list[str] = []
    anomaly_count = 0
    physical_damage_noted = False

    if fa is not None:
        source_ids.append(str(fa.id))
        summary = fa.summary if isinstance(fa.summary, dict) else {}
        phys = summary.get('physical_damage') or {}
        if isinstance(phys, dict) and phys.get('has_physical_damage'):
            physical_damage_noted = True
            limitations.append(
                'Physical damage or image-quality degradation detected (e.g. creases, tears, blur, or glare). '
                'Physical damage is NOT treated as proof of digital tampering.'
            )

        for f in bundle.forensic_findings:
            dtype = f.detection_type
            fstatus = f.status
            fsev = f.severity
            if fstatus in (ForensicFindingStatus.NO_ANOMALY_DETECTED, ForensicFindingStatus.NOT_APPLICABLE):
                continue
            if fstatus == ForensicFindingStatus.ANALYSIS_FAILED:
                limitations.append(f'{dtype} module failed to complete analysis.')
                continue
            # Missing metadata is UNKNOWN / non-suspicious (0 penalty)
            if dtype == 'METADATA' and fstatus == ForensicFindingStatus.NEEDS_REVIEW:
                limitations.append(
                    'Metadata inspection returned incomplete or stripped metadata (common for scans/messaging apps; 0 risk penalty).'
                )
                continue

            if fstatus == ForensicFindingStatus.POTENTIAL_ANOMALY:
                anomaly_count += 1
                if dtype in _HIGH_DIGITAL_TYPES and fsev == ForensicSeverity.HIGH:
                    pts, sev = 30.0, 'HIGH'
                elif dtype in _HIGH_DIGITAL_TYPES and fsev == ForensicSeverity.MEDIUM:
                    pts, sev = 18.0, 'MEDIUM'
                elif dtype == 'STAMP_SIGNATURE':
                    pts, sev = 12.0, 'LOW'
                    limitations.append('Stamp/ink color segmentation is heuristic only, not official stamp authentication.')
                elif dtype == 'METADATA':
                    pts, sev = 12.0, 'LOW'
                else:
                    pts, sev = 10.0, 'LOW'
                raw_score += pts
                findings.append({
                    'dedup_key': f'forensics:{dtype}:{fstatus}',
                    'source_module': 'FORENSICS',
                    'source_record_id': str(f.id),
                    'source_route': SOURCE_ROUTES['FORENSICS'],
                    'title': f.title or f'{dtype.replace("_", " ").title()} anomaly',
                    'severity': sev,
                    'risk_contribution': pts,
                    'explanation': f.description,
                    'evidence_reference': f.evidence_reference or f'ForensicAnalysis v{fa.version} ({dtype})',
                    'review_recommendation': 'Inspect the highlighted evidence overlay side-by-side with the original page.',
                    'metadata': {'detection_type': dtype, 'status': fstatus, 'original_severity': fsev},
                })
            elif fstatus == ForensicFindingStatus.NEEDS_REVIEW:
                # Cautious low review weight for non-metadata review flags
                if dtype == 'PORTRAIT':
                    limitations.append('Portrait localization identifies portrait region only; it does not prove replacement.')
                elif dtype == 'STAMP_SIGNATURE':
                    limitations.append('Stamp/ink analysis requires manual officer confirmation.')
                else:
                    pts = 6.0
                    raw_score += pts
                    findings.append({
                        'dedup_key': f'forensics:{dtype}:{fstatus}',
                        'source_module': 'FORENSICS',
                        'source_record_id': str(f.id),
                        'source_route': SOURCE_ROUTES['FORENSICS'],
                        'title': f.title or f'{dtype.replace("_", " ").title()} needs review',
                        'severity': 'LOW',
                        'risk_contribution': pts,
                        'explanation': f.description,
                        'evidence_reference': f.evidence_reference or f'ForensicAnalysis v{fa.version} ({dtype})',
                        'review_recommendation': 'Review forensic evidence artifact manually.',
                        'metadata': {'detection_type': dtype, 'status': fstatus},
                    })

    # Independent AI Forensic Engine (e.g. TruFor) — NEVER convert raw score into probability!
    if ai_ready and ai_fa is not None:
        source_ids.append(str(ai_fa.id))
        limitations.append(
            f'{ai_fa.model_name} raw output is an uncalibrated localization signal, NOT a calibrated fraud probability.'
        )
        raw_meta = ai_fa.raw_metadata if isinstance(ai_fa.raw_metadata, dict) else {}
        ai_phys = raw_meta.get('physical_damage') or {}
        if isinstance(ai_phys, dict) and ai_phys.get('has_physical_damage'):
            physical_damage_noted = True
            if not any('Physical damage' in l for l in limitations):
                limitations.append(
                    'Physical damage/image-quality limitation detected on the page; AI attention maps may react to folds, tears, or blur.'
                )

        if ai_fa.assessment == AIForensicAssessment.POTENTIAL_ANOMALY:
            # Uncalibrated deep-learning localization signal: do NOT assign HIGH severity solely
            # from uncalibrated AI output. Assign MEDIUM with explicit calibration rationale;
            # the recommendation engine still triggers mandatory FORENSIC REVIEW REQUIRED.
            pts = 15.0 if physical_damage_noted else 24.0
            sev = 'MEDIUM'
            raw_score += pts
            severity_rationale = (
                'Assigned MEDIUM (not HIGH) because the deep-learning localization output is uncalibrated '
                'and cannot independently prove digital forgery.'
            )
            if physical_damage_noted:
                severity_rationale += ' Provisional weight was further moderated due to observed physical damage.'
            findings.append({
                'dedup_key': f'forensics:ai:{ai_fa.model_name}:POTENTIAL_ANOMALY',
                'source_module': 'FORENSICS',
                'source_record_id': str(ai_fa.id),
                'source_route': SOURCE_ROUTES['FORENSICS'],
                'title': f'{ai_fa.model_name} flagged potential manipulation region',
                'severity': sev,
                'risk_contribution': pts,
                'explanation': (
                    f'AI forensic localization ({ai_fa.model_name} {ai_fa.model_version}) identified region(s) '
                    f'exhibiting potential manipulation evidence on page {ai_fa.page_num}. '
                    f'{severity_rationale}'
                ),
                'evidence_reference': f'AIForensicAnalysis {ai_fa.id} (p{ai_fa.page_num})',
                'review_recommendation': 'Inspect the AI manipulation heatmap and reliability map manually before drawing conclusions.',
                'metadata': {
                    'model_name': ai_fa.model_name,
                    'model_version': ai_fa.model_version,
                    'assessment': ai_fa.assessment,
                    'calibrated': False,
                    'severity_rationale': severity_rationale,
                    'physical_damage_noted': physical_damage_noted,
                    'mandatory_forensic_review': True,
                },
            })
        elif ai_fa.assessment == AIForensicAssessment.NEEDS_REVIEW:
            pts = 6.0 if physical_damage_noted else 10.0
            raw_score += pts
            findings.append({
                'dedup_key': f'forensics:ai:{ai_fa.model_name}:NEEDS_REVIEW',
                'source_module': 'FORENSICS',
                'source_record_id': str(ai_fa.id),
                'source_route': SOURCE_ROUTES['FORENSICS'],
                'title': f'{ai_fa.model_name} recommends manual inspection',
                'severity': 'LOW',
                'risk_contribution': pts,
                'explanation': (
                    f'{ai_fa.model_name} returned NEEDS_REVIEW on page {ai_fa.page_num}. '
                    'Manual inspection is required alongside physical-damage context.'
                ),
                'evidence_reference': f'AIForensicAnalysis {ai_fa.id} (p{ai_fa.page_num})',
                'review_recommendation': 'Review the AI heatmap and reliability map with physical-damage notes.',
                'metadata': {'model_name': ai_fa.model_name, 'assessment': ai_fa.assessment},
            })
    elif ai_fa is not None and ai_fa.status != AIForensicStatus.COMPLETED:
        limitations.append(f'AI forensic module ({ai_fa.model_name}) status: {ai_fa.status}.')

    score = round(min(100.0, raw_score), 2)
    why_partial: list[str] = []
    if not trad_ready:
        why_partial.append('Traditional Phase 4 forensic modules did not complete on this document.')
    if not ai_ready:
        why_partial.append('Independent AI forensic localization (e.g. TruFor) has not completed for this document.')
    partial = bool(why_partial)
    parts = []
    if trad_ready and fa is not None:
        parts.append(f'traditional forensics v{fa.version} ({anomaly_count} anomaly finding(s))')
    if ai_ready and ai_fa is not None:
        parts.append(f'{ai_fa.model_name} ({ai_fa.assessment})')
    explanation = f"Evaluated {' and '.join(parts)}."
    if score == 0.0:
        explanation += ' No digital tampering anomalies contributed positive risk.'

    return {
        'component': 'FORENSICS',
        'label': 'Forensic Tampering Analysis',
        'weight': weight,
        'score': score,
        'eligible': True,
        'evidence_status': 'COMPLETED' if not partial else 'PARTIAL',
        'coverage_state': 'partial' if partial else 'completed',
        'source_record_ids': source_ids,
        'findings': findings,
        'explanation': explanation,
        'limitations': limitations,
        'why_partial': why_partial,
    }
