"""Officer-facing presentation layer for Phase 5 Face Verification.

Strictly separates FOUR independent results so one status never overwrites another:
  A. Facial similarity (computed directly from raw cosine score vs. configured threshold)
  B. Image quality (GOOD / DEGRADED (USABLE) / UNUSABLE per source)
  C. Liveness / anti-spoofing (VERIFIED / NOT VERIFIED — STATIC IMAGE / ADVISORY)
  D. Officer decision (PENDING REVIEW / APPROVED / ESCALATED / REJECTED)
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from ai.face_verification.configuration import FaceEngineConfig
from ai.face_verification.quality import resolve_quality_tier
from ai.face_verification.similarity import interpret_raw_similarity

from .models import FaceVerification, FaceVerificationStatus, LivenessStatus, OfficerReviewDecision

STATIC_UPLOAD_LIVENESS_MSG = (
    'Liveness not verified — a static image cannot establish physical presence.'
)

LIVENESS_LABELS = {
    LivenessStatus.LIVE_EVIDENCE: 'ADVISORY — LIVE EVIDENCE',
    LivenessStatus.PRINT_ATTACK_SUSPECTED: 'PRINT ATTACK SUSPECTED (ADVISORY)',
    LivenessStatus.SCREEN_REPLAY_SUSPECTED: 'SCREEN REPLAY SUSPECTED (ADVISORY)',
    LivenessStatus.LIVENESS_REVIEW: 'LIVENESS REVIEW (ADVISORY)',
    LivenessStatus.LIVENESS_NOT_VERIFIED: 'NOT VERIFIED — STATIC IMAGE',
    LivenessStatus.LIVENESS_UNAVAILABLE: 'LIVENESS UNAVAILABLE',
    LivenessStatus.INSUFFICIENT_EVIDENCE: 'INSUFFICIENT EVIDENCE',
}

REVIEW_REQUIRED_STATUSES = {
    FaceVerificationStatus.INCONCLUSIVE,
    FaceVerificationStatus.LIVENESS_REVIEW,
    FaceVerificationStatus.LIVENESS_NOT_VERIFIED,
}


CALIBRATED_SIMILARITY_DISCLAIMER = (
    'Cosine similarity is a mathematical embedding similarity metric in [-1, 1], '
    'NOT a percentage probability of identity.'
)
UNCALIBRATED_SIMILARITY_DISCLAIMER = (
    'Cosine similarity is an experimental, uncalibrated mathematical similarity metric '
    'in [-1, 1], NOT a percentage probability of identity.'
)

_PASSED_STAGE_STATUSES = {'COMPLETED'}
_WARNING_STAGE_STATUSES = {
    'DEGRADED_USABLE',
    'ABOVE_MATCH_THRESHOLD',
    'BELOW_MATCH_THRESHOLD',
    'UNCERTAIN_BORDERLINE',
    'HIGH_SIMILARITY_DETECTED',
    'HIGH_SIMILARITY_MANUAL_REVIEW',
    'LOW_SIMILARITY_DETECTED',
    'REVIEW_REQUIRED',
    'ADVISORY_LIVE_EVIDENCE',
    'LIVENESS_REVIEW',
    'PRINT_ATTACK_SUSPECTED',
    'SCREEN_REPLAY_SUSPECTED',
}
_UNVERIFIED_STAGE_STATUSES = {
    'NOT_VERIFIED',
    'LIVENESS_NOT_VERIFIED',
    'LIVENESS_UNAVAILABLE',
}


def summarize_pipeline_stages(stages: list[dict[str, Any]]) -> dict[str, int]:
    """Count the 8 technical stages strictly from backend stage statuses (excludes officer review)."""
    tech = [st for st in stages if st.get('key') != 'officer_review']
    passed = 0
    warnings = 0
    unverified = 0
    not_completed = 0
    for st in tech:
        status = str(st.get('status') or '').upper()
        if status in _PASSED_STAGE_STATUSES:
            passed += 1
        elif status in _WARNING_STAGE_STATUSES:
            warnings += 1
        elif status in _UNVERIFIED_STAGE_STATUSES:
            unverified += 1
        else:
            not_completed += 1
    return {
        'total_technical': len(tech),
        'assessed': passed + warnings + unverified,
        'passed': passed,
        'warnings': warnings,
        'unverified': unverified,
        'not_completed': not_completed,
    }


def _effective_quality_summary(quality: dict[str, Any] | None, cfg: FaceEngineConfig) -> dict[str, Any]:
    """Derive effective GOOD / DEGRADED (USABLE) / UNUSABLE state from actual measurements."""
    if not isinstance(quality, dict):
        return {'tier': 'UNUSABLE', 'usable': False, 'label': 'UNUSABLE'}
    status = str(quality.get('overall_status') or '').upper()
    if status in {'NO_FACE', 'TOO_SMALL', 'UNUSABLE'}:
        return {'tier': 'UNUSABLE', 'usable': False, 'label': status}
    tier = resolve_quality_tier(quality, cfg=cfg)
    if tier == 'GOOD':
        return {'tier': 'GOOD', 'usable': True, 'label': 'GOOD'}
    if tier == 'DEGRADED':
        return {'tier': 'DEGRADED', 'usable': True, 'label': 'DEGRADED (USABLE)'}
    return {'tier': 'UNUSABLE', 'usable': False, 'label': 'UNUSABLE'}


def requires_override_reason(obj: FaceVerification) -> bool:
    """True when an officer Approve/Reject decision overrides an uncalibrated or non-final result."""
    return (not obj.threshold_calibrated) or (
        obj.verification_status in REVIEW_REQUIRED_STATUSES
    )


def _stage_lookup(obj: FaceVerification) -> dict[str, dict[str, Any]]:
    raw = obj.stages if isinstance(obj.stages, list) else []
    return {
        str(item.get('stage')): item
        for item in raw
        if isinstance(item, dict) and item.get('stage')
    }


def _resolve_detection_stage(face: dict[str, Any] | None, stored: dict[str, Any] | None, *, is_failed: bool, error_text: str, is_selfie: bool) -> str:
    if stored and stored.get('status'):
        return str(stored['status'])
    if is_selfie and 'multiple' in error_text.lower() and 'face' in error_text.lower():
        return 'MULTIPLE_FACES_DETECTED'
    if isinstance(face, dict) and face.get('detected'):
        count = int(face.get('face_count') or 1)
        if is_selfie and count > 1:
            return 'MULTIPLE_FACES_DETECTED'
        return 'COMPLETED'
    if is_failed:
        return 'FAILED'
    if isinstance(face, dict) and 'detected' in face:
        return 'NO_FACE_DETECTED'
    return 'SKIPPED'


def _resolve_quality_stage(
    quality: dict[str, Any] | None,
    face: dict[str, Any] | None,
    eff: dict[str, Any],
    *,
    is_failed: bool,
) -> tuple[str, str]:
    if isinstance(face, dict) and face.get('detected') is False:
        return 'NO_FACE_DETECTED', 'NO_FACE'
    if eff['tier'] == 'GOOD':
        return 'COMPLETED', 'GOOD'
    if eff['tier'] == 'DEGRADED':
        return 'DEGRADED_USABLE', 'DEGRADED (USABLE)'
    if is_failed and not (isinstance(quality, dict) and quality.get('metrics')):
        return 'SKIPPED', 'UNKNOWN'
    return 'INSUFFICIENT_EVIDENCE', eff['label']


def _evaluate_independent_similarity(
    sim: float | None,
    *,
    unusable: bool,
    degraded: bool,
    calibrated: bool,
    cfg: FaceEngineConfig,
) -> tuple[str, str]:
    """Return (display_interpretation, pipeline_stage_status) strictly from similarity math + quality."""
    if sim is None:
        return 'NOT AVAILABLE', 'INSUFFICIENT_EVIDENCE'
    if unusable:
        return 'INSUFFICIENT EVIDENCE', 'INSUFFICIENT_EVIDENCE'
    if not calibrated:
        label = interpret_raw_similarity(sim, cfg, degraded=degraded)
        if sim >= cfg.cosine_match_threshold:
            return label, ('HIGH_SIMILARITY_MANUAL_REVIEW' if degraded else 'HIGH_SIMILARITY_DETECTED')
        if sim <= cfg.cosine_no_match_threshold:
            return label, 'LOW_SIMILARITY_DETECTED'
        return 'UNCERTAIN / BORDERLINE (EXPERIMENTAL)', 'UNCERTAIN_BORDERLINE'

    if sim >= cfg.cosine_match_threshold:
        return 'ABOVE MATCH THRESHOLD', 'ABOVE_MATCH_THRESHOLD'
    if sim <= cfg.cosine_no_match_threshold:
        return 'BELOW MATCH THRESHOLD', 'BELOW_MATCH_THRESHOLD'
    return 'UNCERTAIN / BORDERLINE', 'UNCERTAIN_BORDERLINE'


def build_pipeline_stages(
    obj: FaceVerification,
    *,
    sim_stage_status: str,
    cfg: FaceEngineConfig,
) -> list[dict[str, Any]]:
    """Build the 8 independent technical stages + Stage 9 officer review strictly from actual state."""
    lookup = _stage_lookup(obj)
    is_failed = obj.verification_status == FaceVerificationStatus.PROCESSING_FAILED
    err_text = obj.error_message or ''
    has_score = obj.similarity_score is not None

    doc_eff = _effective_quality_summary(obj.document_quality, cfg)
    selfie_eff = _effective_quality_summary(obj.selfie_quality, cfg)

    doc_det_status = _resolve_detection_stage(
        obj.document_face, lookup.get('document_portrait_detection'),
        is_failed=is_failed, error_text=err_text, is_selfie=False,
    )
    selfie_det_status = _resolve_detection_stage(
        obj.selfie_face, lookup.get('selfie_face_detection'),
        is_failed=is_failed, error_text=err_text, is_selfie=True,
    )
    doc_q_status, doc_q_label = _resolve_quality_stage(obj.document_quality, obj.document_face, doc_eff, is_failed=is_failed)
    selfie_q_status, selfie_q_label = _resolve_quality_stage(obj.selfie_quality, obj.selfie_face, selfie_eff, is_failed=is_failed)

    stored_align = lookup.get('face_alignment') or lookup.get('alignment_and_embedding')
    stored_embed = lookup.get('embedding_generation') or lookup.get('alignment_and_embedding')
    if stored_align and stored_align.get('status'):
        align_status = str(stored_align['status'])
    else:
        align_status = 'COMPLETED' if has_score else 'SKIPPED'

    if stored_embed and stored_embed.get('status'):
        embed_status = str(stored_embed['status'])
        embed_dim = stored_embed.get('embedding_dim')
    else:
        embed_status = 'COMPLETED' if has_score else 'SKIPPED'
        embed_dim = None

    final_sim_status = 'FAILED' if is_failed else sim_stage_status

    is_static = obj.capture_source != 'camera' or obj.liveness_status == LivenessStatus.LIVENESS_NOT_VERIFIED
    if is_static:
        liveness_stage_status = 'NOT_VERIFIED'
        liveness_detail = 'Static image upload'
    elif obj.liveness_status == LivenessStatus.LIVE_EVIDENCE:
        liveness_stage_status = 'ADVISORY_LIVE_EVIDENCE'
        liveness_detail = 'Passive single-frame (advisory)'
    else:
        liveness_stage_status = str(obj.liveness_status or LivenessStatus.LIVENESS_UNAVAILABLE)
        liveness_detail = 'Advisory passive check' if (obj.liveness_details or {}).get('advisory_only') else ''

    raw_decision = str(obj.officer_review_decision or OfficerReviewDecision.PENDING)
    review_stage_status = 'PENDING_REVIEW' if raw_decision == OfficerReviewDecision.PENDING else raw_decision

    return [
        {
            'key': 'document_portrait_detection',
            'label': 'Document portrait detection',
            'status': doc_det_status,
            'detail': (
                f"{obj.document_face.get('face_count', 0)} face(s)"
                if isinstance(obj.document_face, dict) and 'face_count' in obj.document_face
                else ''
            ),
        },
        {
            'key': 'selfie_face_detection',
            'label': 'Selfie face detection',
            'status': selfie_det_status,
            'detail': (
                f"{obj.selfie_face.get('face_count', 0)} face(s)"
                if isinstance(obj.selfie_face, dict) and 'face_count' in obj.selfie_face
                else ''
            ),
        },
        {
            'key': 'document_image_quality_assessment',
            'label': 'Document image quality assessment',
            'status': doc_q_status,
            'detail': doc_q_label if doc_q_label != 'UNKNOWN' else '',
        },
        {
            'key': 'selfie_image_quality_assessment',
            'label': 'Selfie image quality assessment',
            'status': selfie_q_status,
            'detail': selfie_q_label if selfie_q_label != 'UNKNOWN' else '',
        },
        {
            'key': 'face_alignment',
            'label': 'Face alignment',
            'status': align_status,
            'detail': '5-point landmark alignment' if align_status == 'COMPLETED' else '',
        },
        {
            'key': 'embedding_generation',
            'label': 'Embedding generation',
            'status': embed_status,
            'detail': f'{embed_dim}-D in-memory only' if embed_dim else ('In-memory only' if embed_status == 'COMPLETED' else ''),
        },
        {
            'key': 'similarity_analysis',
            'label': 'Similarity analysis',
            'status': final_sim_status,
            'detail': f'cosine {float(obj.similarity_score):.4f}' if has_score else '',
        },
        {
            'key': 'liveness_assessment',
            'label': 'Liveness assessment',
            'status': liveness_stage_status,
            'detail': liveness_detail,
        },
        {
            'key': 'officer_review',
            'label': 'Officer review',
            'status': review_stage_status,
            'detail': obj.reviewed_by.full_name if obj.reviewed_by_id and obj.reviewed_by else '',
        },
    ]


def build_presentation(obj: FaceVerification) -> dict[str, Any]:
    """Compute strictly decoupled officer-facing fields from any FaceVerification record."""
    cfg = FaceEngineConfig.from_env()
    sim = float(obj.similarity_score) if obj.similarity_score is not None else None
    doc_eff = _effective_quality_summary(obj.document_quality, cfg)
    selfie_eff = _effective_quality_summary(obj.selfie_quality, cfg)
    unusable = (not doc_eff['usable']) or (not selfie_eff['usable'])
    degraded = (not unusable) and (doc_eff['tier'] == 'DEGRADED' or selfie_eff['tier'] == 'DEGRADED')
    calibrated = bool(obj.threshold_calibrated)
    is_static = obj.capture_source != 'camera' or obj.liveness_status == LivenessStatus.LIVENESS_NOT_VERIFIED

    # A. Facial similarity (strictly independent of liveness & officer decision!)
    similarity_interpretation, sim_stage_status = _evaluate_independent_similarity(
        sim, unusable=unusable, degraded=degraded, calibrated=calibrated, cfg=cfg,
    )

    # B. Image quality summary (strictly independent)
    quality_summary_label = f"Document: {doc_eff['label']} · Selfie: {selfie_eff['label']}"

    # Top headline reflects biometric similarity honestly without conflating liveness or officer review
    if obj.verification_status == FaceVerificationStatus.PROCESSING_FAILED:
        assessment_status = 'PROCESSING FAILED'
    elif sim is None or unusable:
        assessment_status = 'INSUFFICIENT EVIDENCE'
    elif calibrated:
        if sim >= cfg.cosine_match_threshold:
            assessment_status = 'HIGH FACIAL SIMILARITY DETECTED'
        elif sim <= cfg.cosine_no_match_threshold:
            assessment_status = 'BELOW MATCH THRESHOLD'
        else:
            assessment_status = 'UNCERTAIN / BORDERLINE'
    else:
        if sim >= cfg.cosine_match_threshold:
            assessment_status = (
                'HIGH SIMILARITY – MANUAL REVIEW' if degraded else 'HIGH SIMILARITY DETECTED'
            )
        elif sim <= cfg.cosine_no_match_threshold:
            assessment_status = 'LOW SIMILARITY DETECTED'
        else:
            assessment_status = 'REVIEW REQUIRED'

    # Clear, non-contradictory officer-facing explanation
    if obj.verification_status == FaceVerificationStatus.PROCESSING_FAILED:
        assessment_explanation = obj.error_message or obj.explanation or (
            'Face verification processing failed. Retry or escalate to manual review.'
        )
    elif sim is None:
        assessment_explanation = obj.explanation or (
            'Insufficient facial evidence to compute a biometric similarity score.'
        )
    elif unusable:
        assessment_explanation = (
            'Severe image quality degradation detected on the document portrait and/or submitted selfie '
            '(such as extreme blur, tiny crop, blackout/whiteout, or extreme pose). '
            'Available evidence is insufficient to establish identity or confirm a mismatch.'
        )
    elif calibrated:
        if sim >= cfg.cosine_match_threshold:
            if doc_eff['tier'] == 'DEGRADED' and selfie_eff['tier'] == 'GOOD':
                quality_clause = 'The document portrait has moderate quality degradation but remains usable for comparison.'
            elif degraded:
                quality_clause = 'Moderate image quality degradation was observed, but both face crops remain usable for comparison.'
            else:
                quality_clause = 'Both face crops meet usable quality requirements.'
            liveness_clause = (
                'Static-image liveness has not been verified.'
                if is_static
                else 'Passive single-frame liveness assessment is advisory only.'
            )
            assessment_explanation = (
                'The facial similarity score exceeds the configured calibrated match threshold. '
                f'{quality_clause} {liveness_clause} '
                'The biometric similarity result is positive, but the overall identity verification '
                'remains subject to officer review.'
            )
        elif sim <= cfg.cosine_no_match_threshold:
            assessment_explanation = (
                f'The facial similarity score ({sim:.4f}) is below the configured non-match threshold '
                f'({cfg.cosine_no_match_threshold:.3f}). Manual officer review is required.'
            )
        else:
            assessment_explanation = (
                f'The facial similarity score ({sim:.4f}) falls within the configured uncertain band '
                f'({cfg.cosine_no_match_threshold:.3f}–{cfg.cosine_match_threshold:.3f}). '
                'Manual officer verification is required.'
            )
    else:
        if sim >= cfg.cosine_match_threshold:
            assessment_explanation = (
                'A high facial embedding similarity was observed between the document portrait '
                'and submitted selfie'
                + (' despite moderate image quality degradation on a usable face crop.' if degraded else ' with usable image quality.')
                + ' Because the matching threshold has not been calibrated using an authorized '
                'identity-verification dataset, this experimental result cannot independently '
                'establish identity. Manual officer review is required.'
            )
        elif sim <= cfg.cosine_no_match_threshold:
            assessment_explanation = (
                'A low facial embedding similarity was observed between the document portrait and '
                'submitted selfie on usable face crops. However, the matching threshold has not '
                'been calibrated using an authorized identity-verification dataset. This '
                'experimental result cannot independently establish identity or confirm a mismatch. '
                'Manual officer review is required.'
            )
        else:
            assessment_explanation = (
                'A borderline facial embedding similarity was observed between the document portrait '
                'and submitted selfie. However, the matching threshold has not been calibrated using '
                'an authorized identity-verification dataset. This experimental result cannot '
                'independently establish identity. Manual officer verification is required.'
            )

    # C. Independent liveness presentation
    if is_static:
        liveness_display_status = 'NOT VERIFIED — STATIC IMAGE'
        liveness_display_explanation = STATIC_UPLOAD_LIVENESS_MSG
    else:
        liveness_display_status = LIVENESS_LABELS.get(obj.liveness_status, str(obj.liveness_status).replace('_', ' '))
        liveness_display_explanation = (obj.liveness_details or {}).get('explanation') or (
            'Passive single-frame anti-spoofing assessment is advisory only and does not prove physical presence.'
        )

    # D. Independent officer decision label
    if obj.officer_review_decision == OfficerReviewDecision.APPROVED:
        decision_label = 'APPROVED'
    elif obj.officer_review_decision == OfficerReviewDecision.ESCALATED:
        decision_label = 'ESCALATED / MANUAL REVIEW'
    elif obj.officer_review_decision == OfficerReviewDecision.REJECTED:
        decision_label = 'REJECTED'
    else:
        decision_label = 'PENDING REVIEW'

    # Accurate calibration-aware disclaimer (never call a calibrated threshold "uncalibrated")
    if sim is None:
        probability_disclaimer = (
            'No similarity score was computed because usable facial evidence was missing.'
        )
    elif calibrated:
        probability_disclaimer = CALIBRATED_SIMILARITY_DISCLAIMER
    else:
        probability_disclaimer = UNCALIBRATED_SIMILARITY_DISCLAIMER

    pipeline_stages = build_pipeline_stages(obj, sim_stage_status=sim_stage_status, cfg=cfg)
    pipeline_summary = summarize_pipeline_stages(pipeline_stages)

    return {
        'assessment_status': assessment_status,
        'assessment_explanation': assessment_explanation,
        'similarity_interpretation': similarity_interpretation,
        'probability_disclaimer': probability_disclaimer,
        'calibration_status': 'CALIBRATED' if calibrated else 'UNCALIBRATED',
        'match_threshold': cfg.cosine_match_threshold,
        'no_match_threshold': cfg.cosine_no_match_threshold,
        'decision_label': decision_label,
        'image_quality_summary': quality_summary_label,
        'document_quality_tier': doc_eff['tier'],
        'document_quality_label': doc_eff['label'],
        'selfie_quality_tier': selfie_eff['tier'],
        'selfie_quality_label': selfie_eff['label'],
        'liveness_display_status': liveness_display_status,
        'liveness_display_explanation': liveness_display_explanation,
        'requires_override_reason': requires_override_reason(obj),
        'pipeline_stages': pipeline_stages,
        'pipeline_summary': pipeline_summary,
    }
