"""Officer-facing presentation layer for Phase 5 Face Verification.

Maps raw persisted model outputs into clear, honest, non-probabilistic terminology
without mutating underlying database records or overclaiming uncalibrated thresholds.
"""

from __future__ import annotations

from typing import Any

from ai.face_verification.configuration import FaceEngineConfig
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


def _is_quality_usable(quality: dict[str, Any] | None) -> bool | None:
    if not isinstance(quality, dict) or 'usable' not in quality:
        return None
    return bool(quality.get('usable'))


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


def _resolve_quality_stage(quality: dict[str, Any] | None, face: dict[str, Any] | None, stored: dict[str, Any] | None, *, is_failed: bool) -> tuple[str, str]:
    q_label = str((quality or {}).get('overall_status') or 'UNKNOWN')
    if stored and stored.get('status'):
        return str(stored['status']), str(stored.get('quality_status') or q_label)
    usable = _is_quality_usable(quality)
    if usable is True:
        return 'COMPLETED', q_label
    if usable is False:
        if isinstance(face, dict) and face.get('detected') is False:
            return 'NO_FACE_DETECTED', q_label
        return 'INSUFFICIENT_EVIDENCE', q_label
    if is_failed:
        return 'SKIPPED', q_label
    return 'SKIPPED', q_label


def build_pipeline_stages(obj: FaceVerification, assessment_status: str) -> list[dict[str, Any]]:
    """Build the canonical 9-stage pipeline view strictly from actual persisted execution state."""
    lookup = _stage_lookup(obj)
    is_failed = obj.verification_status == FaceVerificationStatus.PROCESSING_FAILED
    err_text = obj.error_message or ''
    has_score = obj.similarity_score is not None

    doc_det_status = _resolve_detection_stage(
        obj.document_face, lookup.get('document_portrait_detection'),
        is_failed=is_failed, error_text=err_text, is_selfie=False,
    )
    selfie_det_status = _resolve_detection_stage(
        obj.selfie_face, lookup.get('selfie_face_detection'),
        is_failed=is_failed, error_text=err_text, is_selfie=True,
    )
    doc_q_status, doc_q_label = _resolve_quality_stage(
        obj.document_quality, obj.document_face,
        lookup.get('document_image_quality_assessment'), is_failed=is_failed,
    )
    selfie_q_status, selfie_q_label = _resolve_quality_stage(
        obj.selfie_quality, obj.selfie_face,
        lookup.get('selfie_image_quality_assessment'), is_failed=is_failed,
    )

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
        sim_status = assessment_status.replace(' ', '_')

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
    doc_usable = _is_quality_usable(obj.document_quality)
    selfie_usable = _is_quality_usable(obj.selfie_quality)
    poor_quality = (doc_usable is False) or (selfie_usable is False)
    calibrated = bool(obj.threshold_calibrated)

    # 1. Independent officer-facing assessment status (never MATCH/NO MATCH unless calibrated!)
    if obj.verification_status == FaceVerificationStatus.PROCESSING_FAILED:
        assessment_status = 'PROCESSING FAILED'
    elif sim is None or poor_quality:
        assessment_status = 'INSUFFICIENT EVIDENCE'
    elif obj.liveness_status in {
        LivenessStatus.PRINT_ATTACK_SUSPECTED,
        LivenessStatus.SCREEN_REPLAY_SUSPECTED,
        LivenessStatus.LIVENESS_REVIEW,
    }:
        assessment_status = 'REVIEW REQUIRED'
    elif not calibrated:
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
    elif poor_quality:
        similarity_interpretation = 'INSUFFICIENT IMAGE QUALITY'
    elif not calibrated:
        similarity_interpretation = interpret_raw_similarity(sim, cfg)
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
    elif poor_quality:
        assessment_explanation = (
            'Image quality degradation detected on the document portrait and/or submitted selfie. '
            'Available evidence is insufficient to establish identity or confirm a mismatch.'
        )
    elif not calibrated:
        if sim >= cfg.cosine_match_threshold:
            assessment_explanation = (
                'A high facial embedding similarity was observed between the document portrait and '
                'submitted selfie. However, the matching threshold has not been calibrated using an '
                'authorized identity-verification dataset. This result cannot independently establish '
                'identity. Manual officer verification is required.'
            )
        elif sim <= cfg.cosine_no_match_threshold:
            assessment_explanation = (
                'A low facial embedding similarity was observed between the document portrait and '
                'submitted selfie. However, the matching threshold has not been calibrated using an '
                'authorized identity-verification dataset. This result cannot independently establish '
                'identity or confirm a mismatch. Manual officer verification is required.'
            )
        else:
            assessment_explanation = (
                'A borderline facial embedding similarity was observed between the document portrait '
                'and submitted selfie. However, the matching threshold has not been calibrated using '
                'an authorized identity-verification dataset. This result cannot independently '
                'establish identity. Manual officer verification is required.'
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

    return {
        'assessment_status': assessment_status,
        'assessment_explanation': assessment_explanation,
        'similarity_interpretation': similarity_interpretation,
        'calibration_status': 'CALIBRATED' if calibrated else 'UNCALIBRATED',
        'liveness_display_status': liveness_display_status,
        'liveness_display_explanation': liveness_display_explanation,
        'requires_override_reason': requires_override_reason(obj),
        'pipeline_stages': build_pipeline_stages(obj, assessment_status),
    }
