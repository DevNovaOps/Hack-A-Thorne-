"""One-to-one cosine similarity comparison with uncalibrated-threshold guardrails.

IMPORTANT:
  Cosine similarity in [-1, 1] is NOT a calibrated probability of identity.
  Never convert raw similarity into a match percentage probability.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from .configuration import FaceEngineConfig, SFACE_MODEL_NAME, SFACE_MODEL_VERSION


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

    doc_usable = bool(doc_quality.get('usable', False))
    selfie_usable = bool(selfie_quality.get('usable', False))

    if not doc_usable or not selfie_usable:
        return {
            'similarity_metric': 'cosine',
            'similarity_score': sim,
            'threshold_version': config.threshold_version,
            'threshold_calibrated': config.threshold_calibrated,
            'match_threshold': config.cosine_match_threshold,
            'no_match_threshold': config.cosine_no_match_threshold,
            'model_name': SFACE_MODEL_NAME,
            'model_version': SFACE_MODEL_VERSION,
            'outcome': 'INCONCLUSIVE',
            'manual_review_required': True,
            'explanation': (
                'Image quality degradation detected on document portrait and/or selfie; '
                'similarity cannot be relied upon to declare a match or identity mismatch.'
            ),
            'probability_disclaimer': (
                'Cosine similarity is an uncalibrated embedding distance metric in [-1, 1], '
                'NOT a percentage probability of identity.'
            ),
        }

    if not config.threshold_calibrated:
        band = (
            'above experimental match reference'
            if sim >= config.cosine_match_threshold
            else ('below experimental non-match reference' if sim <= config.cosine_no_match_threshold else 'in borderline zone')
        )
        return {
            'similarity_metric': 'cosine',
            'similarity_score': sim,
            'threshold_version': config.threshold_version,
            'threshold_calibrated': False,
            'match_threshold': config.cosine_match_threshold,
            'no_match_threshold': config.cosine_no_match_threshold,
            'model_name': SFACE_MODEL_NAME,
            'model_version': SFACE_MODEL_VERSION,
            'outcome': 'INCONCLUSIVE',
            'manual_review_required': True,
            'explanation': (
                f'Raw cosine similarity is {sim:.4f} ({band}). Because thresholds have not yet been calibrated '
                'on an authorized ID-document-to-selfie evaluation dataset, this model is experimental and '
                'returns INCONCLUSIVE for officer review.'
            ),
            'probability_disclaimer': (
                'Cosine similarity is an uncalibrated embedding distance metric in [-1, 1], '
                'NOT a percentage probability of identity.'
            ),
        }

    if sim >= config.cosine_match_threshold:
        outcome = 'MATCH'
        manual = False
        explanation = f'Cosine similarity {sim:.4f} meets configured match threshold ({config.cosine_match_threshold:.2f}).'
    elif sim <= config.cosine_no_match_threshold:
        outcome = 'NO_MATCH'
        manual = True
        explanation = f'Cosine similarity {sim:.4f} is below configured non-match threshold ({config.cosine_no_match_threshold:.2f}).'
    else:
        outcome = 'INCONCLUSIVE'
        manual = True
        explanation = (
            f'Cosine similarity {sim:.4f} falls in the uncertain band '
            f'({config.cosine_no_match_threshold:.2f}–{config.cosine_match_threshold:.2f}); manual review required.'
        )

    return {
        'similarity_metric': 'cosine',
        'similarity_score': sim,
        'threshold_version': config.threshold_version,
        'threshold_calibrated': True,
        'match_threshold': config.cosine_match_threshold,
        'no_match_threshold': config.cosine_no_match_threshold,
        'model_name': SFACE_MODEL_NAME,
        'model_version': SFACE_MODEL_VERSION,
        'outcome': outcome,
        'manual_review_required': manual,
        'explanation': explanation,
        'probability_disclaimer': (
            'Cosine similarity is an uncalibrated embedding distance metric in [-1, 1], '
            'NOT a percentage probability of identity.'
        ),
    }
