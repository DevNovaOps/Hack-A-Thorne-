"""Officer-facing presentation layer for Phase 5 Face Verification.

Maps raw persisted model outputs and measured quality metrics into clear, honest,
non-probabilistic terminology without mutating underlying database records or
overclaiming uncalibrated thresholds.
"""

from __future__ import annotations

from typing import Any

from ai.face_verification.configuration import FaceEngineConfig
from ai.face_verification.quality import resolve_quality_tier
from ai.face_verification.similarity import interpret_raw_similarity

from .models import FaceVerification, FaceVerificationStatus, LivenessStatus, OfficerReviewDecision

STATIC_UPLOAD_LIVENESS_MSG = (
    'Liveness not verified — a static image cannot establish physical presence.'
)

LIVENESS_LABELS = {
    LivenessStatus.LIVE_EVIDENCE: 'LIVE EVIDENCE',
    LivenessStatus.PRINT_ATTACK_SUSPECTED: 'PRINT ATTACK SUSPECTED',
    LivenessStatus.SCREEN_REPLAY_SUSPECTED: 'SCREEN REPLAY SUSPECTED',
    LivenessStatus.LIVENESS_REVIEW: 'LIVENESS REVIEW',
    LivenessStatus.LIVENESS_NOT_VERIFIED: 'LIVENESS NOT VERIFIED',
    LivenessStatus.LIVENESS_UNAVAILABLE: 'LIVENESS UNAVAILABLE',
    LivenessStatus.INSUFFICIENT_EVIDENCE: 'INSUFFICIENT EVIDENCE',
}

REVIEW_REQUIRED_STATUSES = {
    FaceVerificationStatus.INCONCLUSIVE,
    FaceVerificationStatus.LIVENESS_REVIEW,
    FaceVerificationStatus.LIVENESS_NOT_VERIFIED,
}


def _effective_quality_summary(quality: dict[str, Any] | None, cfg: FaceEngineConfig) -> dict[str, Any]:
    """Derive effective GOOD / DEGRADED (usable) / UNUSABLE state from actual measurements."""
    if not isinstance(quality, dict):
        return {'tier': 'UNUSABLE', 'usable': False, 'label': 'UNUSABLE'}
    status = str(quality.get('overall_status') or '').upper()
    if status in {'NO_FACE', 'TOO_SMALL', 'UNUSABLE'}:
        return {'tier': 'UNUSABLE', 'usable': False, 'label': status}
    tier = resolve_quality_tier(quality, cfg=cfg)
    if tier == 'GOOD':
        return {'tier': 'GOOD', 'usable': True, 'label': 'GOOD'}
    if tier == 'DEGRADED':
        return {'tier': 'DEGRADED', 'usable': True, 'label': 'DEGRADED (usable)'}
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
        return 'DEGRADED_USABLE', 'DEGRADED (usable)'
    if is_failed and not (isinstance(quality, dict) and quality.get('metrics')):
        return 'SKIPPED', 'UNKNOWN'
    return 'INSUFFICIENT_EVIDENCE', eff['label']


def build_pipeline_stages(obj: FaceVerification, assessment_status: str, cfg: FaceEngineConfig) -> list[dict[str, Any]]:
    """Build the canonical 9-stage pipeline view strictly from actual persisted execution state."""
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

    if is_failed:
        sim_status = 'FAILED'
    elif not has_score:
        sim_status = 'INSUFFICIENT_EVIDENCE'
    else:
        sim_status = assessment_status.replace(' ', '_').replace('–', '-')

    liveness_status = str(obj.liveness_status or LivenessStatus.LIVENESS_NOT_VERIFIED)
    review_status = str(obj.officer_review_decision or OfficerReviewDecision.PENDING)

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
            'status': sim_status,
            'detail': f'cosine {float(obj.similarity_score):.4f}' if has_score else '',
        },
        {
            'key': 'liveness_assessment',
            'label': 'Liveness assessment',
            'status': liveness_status,
            'detail': 'Advisory passive check' if (obj.liveness_details or {}).get('advisory_only') else '',
        },
        {
            'key': 'officer_review',
            'label': 'Officer review',
            'status': review_status,
            'detail': obj.reviewed_by.full_name if obj.reviewed_by_id and obj.reviewed_by else '',
        },
    ]


def build_presentation(obj: FaceVerification) -> dict[str, Any]:
    """Compute officer-facing biometric presentation fields from any FaceVerification record."""
    cfg = FaceEngineConfig.from_env()
    sim = float(obj.similarity_score) if obj.similarity_score is not None else None
    doc_eff = _effective_quality_summary(obj.document_quality, cfg)
    selfie_eff = _effective_quality_summary(obj.selfie_quality, cfg)
    unusable = (not doc_eff['usable']) or (not selfie_eff['usable'])
    degraded = (not unusable) and (doc_eff['tier'] == 'DEGRADED' or selfie_eff['tier'] == 'DEGRADED')
    calibrated = bool(obj.threshold_calibrated)

    # Officer-facing quality summary derived from measured metrics
    quality_summary_label = f"Document: {doc_eff['label']} · Selfie: {selfie_eff['label']}"

    # 1. Independent officer-facing assessment status (never MATCH/NO MATCH unless calibrated!)
    if obj.verification_status == FaceVerificationStatus.PROCESSING_FAILED:
        assessment_status = 'PROCESSING FAILED'
    elif sim is None or unusable:
        assessment_status = 'INSUFFICIENT EVIDENCE'
    elif obj.liveness_status in {
        LivenessStatus.PRINT_ATTACK_SUSPECTED,
        LivenessStatus.SCREEN_REPLAY_SUSPECTED,
        LivenessStatus.LIVENESS_REVIEW,
    }:
        assessment_status = 'REVIEW REQUIRED'
    elif not calibrated:
        if sim >= cfg.cosine_match_threshold:
            assessment_status = (
                'HIGH SIMILARITY – MANUAL REVIEW' if degraded else 'HIGH SIMILARITY DETECTED'
            )
        elif sim <= cfg.cosine_no_match_threshold:
            assessment_status = 'LOW SIMILARITY DETECTED'
        else:
            assessment_status = 'REVIEW REQUIRED'
    elif obj.verification_status == FaceVerificationStatus.MATCH:
        assessment_status = 'MATCH THRESHOLD CALIBRATED'
    elif obj.verification_status == FaceVerificationStatus.NO_MATCH:
        assessment_status = 'NO MATCH THRESHOLD CALIBRATED'
    elif obj.verification_status == FaceVerificationStatus.LIVENESS_NOT_VERIFIED:
        assessment_status = 'NOT VERIFIED'
    else:
        assessment_status = 'REVIEW REQUIRED'

    # 2. Similarity interpretation (never probabilistic!)
    if sim is None:
        similarity_interpretation = 'NOT AVAILABLE'
    elif unusable:
        similarity_interpretation = 'INSUFFICIENT IMAGE QUALITY'
    elif not calibrated:
        similarity_interpretation = interpret_raw_similarity(sim, cfg, degraded=degraded)
    elif obj.verification_status == FaceVerificationStatus.MATCH:
        similarity_interpretation = 'ABOVE CALIBRATED MATCH THRESHOLD'
    elif obj.verification_status == FaceVerificationStatus.NO_MATCH:
        similarity_interpretation = 'BELOW CALIBRATED NON-MATCH THRESHOLD'
    else:
        similarity_interpretation = 'BORDERLINE (CALIBRATED UNCERTAIN BAND)'

    # 3. Clear officer-facing explanation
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
    elif not calibrated:
        if sim >= cfg.cosine_match_threshold:
            if degraded:
                assessment_explanation = (
                    'A high facial embedding similarity was observed between the document portrait '
                    'and submitted selfie despite moderate image quality degradation on a usable '
                    'face crop. Because the matching threshold has not been calibrated using an '
                    'authorized identity-verification dataset, this experimental result cannot '
                    'independently establish identity. Manual officer review is required.'
                )
            else:
                assessment_explanation = (
                    'A high facial embedding similarity was observed between the document portrait '
                    'and submitted selfie with usable image quality. However, the matching threshold '
                    'has not been calibrated using an authorized identity-verification dataset. '
                    'This experimental result cannot independently establish identity. '
                    'Manual officer verification is required.'
                )
        elif sim <= cfg.cosine_no_match_threshold:
            assessment_explanation = (
                'A low facial embedding similarity was observed between the document portrait and '
                'submitted selfie on usable face crops. However, the matching threshold has not '
                'been calibrated using an authorized identity-verification dataset. This '
                'experimental result cannot independently establish identity or confirm a mismatch. '
                'Manual officer verification is required.'
            )
        else:
            assessment_explanation = (
                'A borderline facial embedding similarity was observed between the document portrait '
                'and submitted selfie. However, the matching threshold has not been calibrated using '
                'an authorized identity-verification dataset. This experimental result cannot '
                'independently establish identity. Manual officer verification is required.'
            )
    else:
        assessment_explanation = obj.explanation or (
            f'Cosine similarity {sim:.4f} evaluated against calibrated threshold configuration '
            f'({obj.threshold_version or "calibrated"}).'
        )

    # 4. Independent liveness presentation
    liveness_display_status = LIVENESS_LABELS.get(obj.liveness_status, str(obj.liveness_status).replace('_', ' '))
    if obj.capture_source != 'camera' or obj.liveness_status == LivenessStatus.LIVENESS_NOT_VERIFIED:
        liveness_display_explanation = STATIC_UPLOAD_LIVENESS_MSG
    else:
        liveness_display_explanation = (obj.liveness_details or {}).get('explanation') or (
            'Passive single-frame anti-spoofing assessment is advisory only and does not prove physical presence.'
        )

    # Reflect actual officer decision once recorded while never mutating AI output
    if obj.officer_review_decision == OfficerReviewDecision.APPROVED:
        decision_label = 'APPROVED'
    elif obj.officer_review_decision == OfficerReviewDecision.ESCALATED:
        decision_label = 'ESCALATED'
    elif obj.officer_review_decision == OfficerReviewDecision.REJECTED:
        decision_label = 'REJECTED'
    elif not calibrated or unusable or obj.manual_review_required:
        decision_label = 'OFFICER REVIEW REQUIRED'
    else:
        decision_label = 'SUBJECT TO STANDARD CHECKS'

    return {
        'assessment_status': assessment_status,
        'assessment_explanation': assessment_explanation,
        'similarity_interpretation': similarity_interpretation,
        'calibration_status': 'CALIBRATED' if calibrated else 'UNCALIBRATED',
        'decision_label': decision_label,
        'image_quality_summary': quality_summary_label,
        'document_quality_tier': doc_eff['tier'],
        'selfie_quality_tier': selfie_eff['tier'],
        'liveness_display_status': liveness_display_status,
        'liveness_display_explanation': liveness_display_explanation,
        'requires_override_reason': requires_override_reason(obj),
        'pipeline_stages': build_pipeline_stages(obj, assessment_status, cfg),
    }
