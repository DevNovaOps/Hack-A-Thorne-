"""One-to-one cosine similarity comparison with quality-aware, uncalibrated-threshold guardrails.

IMPORTANT:
  Cosine similarity in [-1, 1] is NOT a calibrated probability of identity.
  Never convert raw similarity into a match percentage probability.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .configuration import FaceEngineConfig, SFACE_MODEL_NAME, SFACE_MODEL_VERSION
from .quality import resolve_quality_tier


def cosine_similarity(emb_a: np.ndarray, emb_b: np.ndarray) -> float:
    """Compute cosine similarity between two 1-D embedding vectors."""
    a = np.asarray(emb_a, dtype=np.float32).reshape(-1)
    b = np.asarray(emb_b, dtype=np.float32).reshape(-1)
    if a.shape != b.shape or a.size == 0:
        raise ValueError(f'Embedding shape mismatch: {a.shape} vs {b.shape}.')
    na = float(np.linalg.norm(a))
    nb = float(np.linalg.norm(b))
    if na <= 1e-8 or nb <= 1e-8 or not (np.isfinite(na) and np.isfinite(nb)):
        raise ValueError('Degenerate or non-finite face embedding supplied.')
    sim = float(np.dot(a, b) / (na * nb))
    return float(np.clip(sim, -1.0, 1.0))


def interpret_raw_similarity(
    raw_cosine: float,
    cfg: FaceEngineConfig | None = None,
    *,
    degraded: bool = False,
) -> str:
    """Return an experimental, non-probabilistic label for a raw cosine similarity score."""
    config = cfg or FaceEngineConfig()
    sim = float(raw_cosine)
    if sim >= config.cosine_match_threshold:
        if degraded:
            return 'HIGH SIMILARITY – MANUAL REVIEW (EXPERIMENTAL)'
        return 'HIGH SIMILARITY DETECTED (EXPERIMENTAL)'
    if sim <= config.cosine_no_match_threshold:
        return 'LOW SIMILARITY DETECTED (EXPERIMENTAL)'
    return 'BORDERLINE RAW SIMILARITY (EXPERIMENTAL)'


def evaluate_similarity_outcome(
    raw_cosine: float,
    *,
    doc_quality: dict[str, Any],
    selfie_quality: dict[str, Any],
    cfg: FaceEngineConfig | None = None,
) -> dict[str, Any]:
    """Produce an explainable 1:1 biometric comparison outcome without fabricating probabilities."""
    config = cfg or FaceEngineConfig()
    sim = round(float(raw_cosine), 5)

    doc_tier = resolve_quality_tier(doc_quality, cfg=config)
    selfie_tier = resolve_quality_tier(selfie_quality, cfg=config)
    unusable = (doc_tier == 'UNUSABLE') or (selfie_tier == 'UNUSABLE')
    degraded = (not unusable) and ((doc_tier == 'DEGRADED') or (selfie_tier == 'DEGRADED'))

    disclaimer = (
        'Cosine similarity is a mathematical embedding similarity metric in [-1, 1], '
        'NOT a percentage probability of identity.'
        if config.threshold_calibrated
        else (
            'Cosine similarity is an experimental, uncalibrated mathematical similarity metric '
            'in [-1, 1], NOT a percentage probability of identity.'
        )
    )

    if unusable:
        return {
            'similarity_metric': 'cosine',
            'similarity_score': sim,
            'similarity_interpretation': 'INSUFFICIENT IMAGE QUALITY',
            'presentation_status': 'INSUFFICIENT EVIDENCE',
            'calibration_status': 'CALIBRATED' if config.threshold_calibrated else 'UNCALIBRATED',
            'threshold_version': config.threshold_version,
            'threshold_calibrated': config.threshold_calibrated,
            'match_threshold': config.cosine_match_threshold,
            'no_match_threshold': config.cosine_no_match_threshold,
            'model_name': SFACE_MODEL_NAME,
            'model_version': SFACE_MODEL_VERSION,
            'outcome': 'INCONCLUSIVE',
            'manual_review_required': True,
            'explanation': (
                'Severe image quality degradation detected on document portrait and/or selfie '
                '(such as extreme blur, tiny crop, blackout/whiteout, or extreme pose). '
                'Available evidence is insufficient to establish identity or confirm a mismatch.'
            ),
            'probability_disclaimer': disclaimer,
        }

    if not config.threshold_calibrated:
        interpretation = interpret_raw_similarity(sim, config, degraded=degraded)
        if sim >= config.cosine_match_threshold:
            if degraded:
                presentation_status = 'HIGH SIMILARITY – MANUAL REVIEW'
                explanation = (
                    'A high facial embedding similarity was observed between the document portrait '
                    'and submitted selfie despite moderate image quality degradation on a usable '
                    'face crop. Because the matching threshold has not been calibrated using an '
                    'authorized identity-verification dataset, this experimental result cannot '
                    'independently establish identity. Manual officer review is required.'
                )
            else:
                presentation_status = 'HIGH SIMILARITY DETECTED'
                explanation = (
                    'A high facial embedding similarity was observed between the document portrait '
                    'and submitted selfie with usable image quality. However, the matching threshold '
                    'has not been calibrated using an authorized identity-verification dataset. '
                    'This experimental result cannot independently establish identity. '
                    'Manual officer verification is required.'
                )
        elif sim <= config.cosine_no_match_threshold:
            presentation_status = 'LOW SIMILARITY DETECTED'
            explanation = (
                'A low facial embedding similarity was observed between the document portrait and '
                'submitted selfie on usable face crops. However, the matching threshold has not '
                'been calibrated using an authorized identity-verification dataset. This '
                'experimental result cannot independently establish identity or confirm a mismatch. '
                'Manual officer verification is required.'
            )
        else:
            presentation_status = 'REVIEW REQUIRED'
            explanation = (
                'A borderline facial embedding similarity was observed between the document portrait '
                'and submitted selfie. However, the matching threshold has not been calibrated using '
                'an authorized identity-verification dataset. This experimental result cannot '
                'independently establish identity. Manual officer verification is required.'
            )
        return {
            'similarity_metric': 'cosine',
            'similarity_score': sim,
            'similarity_interpretation': interpretation,
            'presentation_status': presentation_status,
            'calibration_status': 'UNCALIBRATED',
            'threshold_version': config.threshold_version,
            'threshold_calibrated': False,
            'match_threshold': config.cosine_match_threshold,
            'no_match_threshold': config.cosine_no_match_threshold,
            'model_name': SFACE_MODEL_NAME,
            'model_version': SFACE_MODEL_VERSION,
            'outcome': 'INCONCLUSIVE',
            'manual_review_required': True,
            'explanation': explanation,
            'probability_disclaimer': disclaimer,
        }

    if sim >= config.cosine_match_threshold:
        outcome = 'MATCH'
        presentation_status = 'HIGH SIMILARITY DETECTED'
        similarity_stage_status = 'ABOVE_MATCH_THRESHOLD'
        interpretation = 'ABOVE MATCH THRESHOLD'
        manual = degraded
        explanation = (
            'The facial similarity score exceeds the configured calibrated match threshold. '
            + (
                'Moderate image quality degradation was observed, but the face crop remains usable for comparison. '
                if degraded
                else 'Both face crops meet usable quality requirements. '
            )
            + 'Overall identity verification remains subject to liveness checks and officer review.'
        )
    elif sim <= config.cosine_no_match_threshold:
        outcome = 'NO_MATCH'
        presentation_status = 'BELOW MATCH THRESHOLD'
        similarity_stage_status = 'BELOW_MATCH_THRESHOLD'
        interpretation = 'BELOW MATCH THRESHOLD'
        manual = True
        explanation = (
            f'Cosine similarity {sim:.4f} falls below the configured non-match threshold '
            f'({config.cosine_no_match_threshold:.3f}). Manual officer review is required.'
        )
    else:
        outcome = 'INCONCLUSIVE'
        presentation_status = 'REVIEW REQUIRED'
        similarity_stage_status = 'UNCERTAIN_BORDERLINE'
        interpretation = 'UNCERTAIN / BORDERLINE'
        manual = True
        explanation = (
            f'Cosine similarity {sim:.4f} falls in the calibrated uncertain band '
            f'({config.cosine_no_match_threshold:.3f}–{config.cosine_match_threshold:.3f}). '
            'Manual officer verification is required.'
        )

    return {
        'similarity_metric': 'cosine',
        'similarity_score': sim,
        'similarity_interpretation': interpretation,
        'similarity_stage_status': similarity_stage_status,
        'presentation_status': presentation_status,
        'calibration_status': 'CALIBRATED',
        'threshold_version': config.threshold_version,
        'threshold_calibrated': True,
        'match_threshold': config.cosine_match_threshold,
        'no_match_threshold': config.cosine_no_match_threshold,
        'model_name': SFACE_MODEL_NAME,
        'model_version': SFACE_MODEL_VERSION,
        'outcome': outcome,
        'manual_review_required': manual,
        'explanation': explanation,
        'probability_disclaimer': disclaimer,
    }
