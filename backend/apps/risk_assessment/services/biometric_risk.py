"""Biometric face verification risk scorer (provisional weight: 20%).

Strict biometric safeguards:
  - Uncalibrated cosine similarity is NOT treated as identity probability (review limitation only).
  - Static-image liveness (NOT VERIFIED) is NOT treated as proof of spoofing (0 spoof penalty).
  - Missing or severely unusable faces yield INSUFFICIENT_EVIDENCE (excluded from denominator).
  - Raw facial embeddings are never accessed, stored, or logged.
"""

from __future__ import annotations

from typing import Any

from ai.face_verification.configuration import FaceEngineConfig
from ai.face_verification.quality import resolve_quality_tier
from apps.face_verification.models import FaceVerificationStatus, LivenessStatus

from .configuration import COMPONENT_WEIGHTS, SOURCE_ROUTES
from .evidence_collector import ScreeningEvidenceBundle


def score_biometric_risk(bundle: ScreeningEvidenceBundle) -> dict[str, Any]:
    """Score persisted Phase 5 face verification evidence strictly without overclaiming."""
    weight = COMPONENT_WEIGHTS['BIOMETRICS']
    fv = bundle.face_verification

    if fv is None:
        return {
            'component': 'BIOMETRICS',
            'label': 'Biometric Verification',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'NOT_RUN',
            'coverage_state': 'not_run',
            'source_record_ids': [],
            'findings': [],
            'explanation': 'Face verification has not been executed yet for this screening case.',
            'limitations': ['No persisted FaceVerification record found.'],
        }

    if fv.verification_status == FaceVerificationStatus.PROCESSING_FAILED:
        return {
            'component': 'BIOMETRICS',
            'label': 'Biometric Verification',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'PROCESSING_FAILED',
            'coverage_state': 'failed',
            'source_record_ids': [str(fv.id)],
            'findings': [],
            'explanation': 'Face verification processing failed before producing a usable comparison.',
            'limitations': [fv.error_message or 'Biometric pipeline processing failed.'],
        }

    cfg = FaceEngineConfig.from_env()
    sim = float(fv.similarity_score) if fv.similarity_score is not None else None
    doc_tier = resolve_quality_tier(fv.document_quality, cfg=cfg)
    selfie_tier = resolve_quality_tier(fv.selfie_quality, cfg=cfg)

    if sim is None or doc_tier == 'UNUSABLE' or selfie_tier == 'UNUSABLE':
        return {
            'component': 'BIOMETRICS',
            'label': 'Biometric Verification',
            'weight': weight,
            'score': None,
            'eligible': False,
            'evidence_status': 'INSUFFICIENT_EVIDENCE',
            'coverage_state': 'unavailable',
            'source_record_ids': [str(fv.id)],
            'findings': [],
            'explanation': (
                'Facial evidence is missing or face crop quality is unusable; biometric comparison '
                'is excluded from the composite score denominator.'
            ),
            'limitations': [
                f'Document quality tier: {doc_tier}. Selfie quality tier: {selfie_tier}.'
            ],
        }

    raw_score = 0.0
    findings: list[dict[str, Any]] = []
    limitations: list[str] = []
    calibrated = bool(fv.threshold_calibrated)

    if doc_tier == 'DEGRADED' or selfie_tier == 'DEGRADED':
        limitations.append(
            f'Moderate face image quality degradation noted (Document: {doc_tier}, Selfie: {selfie_tier}); '
            'crops remain usable for comparison.'
        )

    # 1. Similarity risk contribution (strictly respects calibration status!)
    if calibrated:
        if sim <= cfg.cosine_no_match_threshold:
            pts = 65.0
            raw_score += pts
            findings.append({
                'dedup_key': 'biometrics:calibrated_mismatch',
                'source_module': 'BIOMETRICS',
                'source_record_id': str(fv.id),
                'source_route': SOURCE_ROUTES['BIOMETRICS'],
                'title': 'Calibrated biometric similarity below non-match threshold',
                'severity': 'HIGH',
                'risk_contribution': pts,
                'explanation': (
                    f'Cosine similarity ({sim:.4f}) is below the configured non-match threshold '
                    f'({cfg.cosine_no_match_threshold:.3f}). Manual officer review is required.'
                ),
                'evidence_reference': f'FaceVerification v{fv.version} ({fv.model_name})',
                'review_recommendation': 'Conduct manual biometric comparison and request secondary ID.',
                'metadata': {'similarity_score': sim, 'threshold_calibrated': True},
            })
        elif sim < cfg.cosine_match_threshold:
            pts = 30.0
            raw_score += pts
            findings.append({
                'dedup_key': 'biometrics:borderline_similarity',
                'source_module': 'BIOMETRICS',
                'source_record_id': str(fv.id),
                'source_route': SOURCE_ROUTES['BIOMETRICS'],
                'title': 'Borderline calibrated biometric similarity',
                'severity': 'MEDIUM',
                'risk_contribution': pts,
                'explanation': (
                    f'Cosine similarity ({sim:.4f}) falls in the uncertain band '
                    f'({cfg.cosine_no_match_threshold:.3f}–{cfg.cosine_match_threshold:.3f}).'
                ),
                'evidence_reference': f'FaceVerification v{fv.version} ({fv.model_name})',
                'review_recommendation': 'Verify identity manually with a live officer inspection.',
                'metadata': {'similarity_score': sim, 'threshold_calibrated': True},
            })
    else:
        limitations.append(
            f'Biometric threshold is uncalibrated (raw cosine similarity={sim:.4f}). '
            'Score is recorded as a review limitation, not an identity probability or automatic mismatch penalty.'
        )

    # 2. Liveness / presentation-attack status (static upload is NOT spoofing!)
    if fv.liveness_status in (LivenessStatus.PRINT_ATTACK_SUSPECTED, LivenessStatus.SCREEN_REPLAY_SUSPECTED):
        pts = 30.0
        raw_score += pts
        findings.append({
            'dedup_key': f'biometrics:liveness:{fv.liveness_status}',
            'source_module': 'BIOMETRICS',
            'source_record_id': str(fv.id),
            'source_route': SOURCE_ROUTES['BIOMETRICS'],
            'title': f'Passive anti-spoofing warning ({fv.liveness_status.replace("_", " ")})',
            'severity': 'HIGH',
            'risk_contribution': pts,
            'explanation': (
                'Passive single-frame MiniFASNetV2 flagged potential presentation-attack cues '
                '(advisory only — does not confirm spoofing).'
            ),
            'evidence_reference': f'FaceVerification v{fv.version} (PAD)',
            'review_recommendation': 'Request live in-person or supervised camera verification.',
            'metadata': {'liveness_status': fv.liveness_status},
        })
    elif fv.liveness_status == LivenessStatus.LIVENESS_NOT_VERIFIED or fv.capture_source != 'camera':
        limitations.append(
            'Liveness not verified — static image upload cannot establish physical presence (not treated as spoofing).'
        )
    elif fv.liveness_status == LivenessStatus.LIVE_EVIDENCE:
        limitations.append(
            'Passive single-frame live evidence is advisory only and does not replace active challenge-response.'
        )

    # 3. Check-level completeness breakdown (explicitly accounts for unverified liveness & calibration)
    check_breakdown: list[dict[str, Any]] = [
        {
            'check': 'document_face_detection',
            'label': 'Document Portrait Detection',
            'status': 'COMPLETED' if bool((fv.document_face or {}).get('detected')) else 'MISSING',
            'note': f"{int((fv.document_face or {}).get('face_count') or 0)} face(s) detected",
        },
        {
            'check': 'selfie_face_detection',
            'label': 'Selfie Face Detection',
            'status': 'COMPLETED' if bool((fv.selfie_face or {}).get('detected')) else 'MISSING',
            'note': f"{int((fv.selfie_face or {}).get('face_count') or 0)} face(s) detected",
        },
        {
            'check': 'quality_assessment',
            'label': 'Image Quality Assessment',
            'status': 'COMPLETED' if (doc_tier == 'GOOD' and selfie_tier == 'GOOD') else 'COMPLETED_WITH_WARNING',
            'note': f'Document: {doc_tier}, Selfie: {selfie_tier}',
        },
        {
            'check': 'alignment_embedding',
            'label': 'Alignment & Embedding Generation',
            'status': 'COMPLETED',
            'note': f'Model: {fv.model_name} (in-memory only)',
        },
        {
            'check': 'similarity_comparison',
            'label': 'Cosine Similarity Comparison',
            'status': 'COMPLETED' if calibrated else 'UNCALIBRATED',
            'note': f'raw cosine {sim:.4f}' + (f' vs threshold {cfg.cosine_match_threshold:.3f}' if calibrated else ' (experimental, uncalibrated)'),
        },
        {
            'check': 'liveness_verification',
            'label': 'Liveness / Presentation-Attack Check',
            'status': (
                'NOT_VERIFIED'
                if fv.liveness_status in (LivenessStatus.LIVENESS_NOT_VERIFIED, LivenessStatus.LIVENESS_UNAVAILABLE)
                else ('ADVISORY' if fv.liveness_status == LivenessStatus.LIVE_EVIDENCE else 'WARNING')
            ),
            'note': (
                'Static image upload cannot establish physical presence.'
                if fv.liveness_status == LivenessStatus.LIVENESS_NOT_VERIFIED or fv.capture_source != 'camera'
                else str(fv.liveness_status).replace('_', ' ')
            ),
        },
    ]
    why_partial: list[str] = []
    if not calibrated:
        why_partial.append('Matching threshold is uncalibrated (experimental similarity comparison).')
    if fv.liveness_status in (LivenessStatus.LIVENESS_NOT_VERIFIED, LivenessStatus.LIVENESS_UNAVAILABLE):
        why_partial.append('Liveness verification is NOT VERIFIED (static image cannot prove physical presence).')
    checks_completed = sum(1 for ch in check_breakdown if ch['status'] in ('COMPLETED', 'COMPLETED_WITH_WARNING', 'ADVISORY'))

    # 4. Officer review note (transparency only — never alters risk score on its own!)
    if fv.officer_review_decision and fv.officer_review_decision != 'PENDING':
        limitations.append(f'Face verification officer review recorded as {fv.officer_review_decision}.')

    score = round(min(100.0, raw_score), 2)
    partial = bool(why_partial)
    explanation = (
        f'Cosine similarity {sim:.4f} '
        + (f'(calibrated threshold {cfg.cosine_match_threshold:.3f}).' if calibrated else '(uncalibrated experimental threshold).')
    )
    if score == 0.0:
        explanation += ' No biometric mismatch or presentation-attack penalties applied.'

    return {
        'component': 'BIOMETRICS',
        'label': 'Biometric Verification',
        'weight': weight,
        'score': score,
        'eligible': True,
        'evidence_status': 'COMPLETED' if not partial else 'PARTIAL',
        'coverage_state': 'partial' if partial else 'completed',
        'source_record_ids': [str(fv.id)],
        'findings': findings,
        'explanation': explanation,
        'limitations': limitations,
        'check_breakdown': check_breakdown,
        'checks_completed': checks_completed,
        'checks_total': len(check_breakdown),
        'why_partial': why_partial,
    }
