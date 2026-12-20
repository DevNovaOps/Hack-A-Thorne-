"""Central provisional configuration for Phase 6 rule-based composite risk scoring.

IMPORTANT LIMITATION:
  Component weights and risk classification bands below are provisional engineering
  defaults, NOT statistically calibrated fraud probabilities or legally authoritative
  determinations. Recalibration requires an authorized, labeled evaluation dataset.
"""

from __future__ import annotations

SCORING_VERSION = 'verishield-risk-v1.1-provisional'

# Standardized officer recommendation labels (decoupled from numerical risk band)
RECOMMENDATION_LABELS = (
    'STANDARD REVIEW',
    'ADDITIONAL DOCUMENT REVIEW',
    'FORENSIC REVIEW REQUIRED',
    'SECONDARY INSPECTION REQUIRED',
    'BIOMETRIC REVIEW REQUIRED',
    'INSUFFICIENT EVIDENCE — FURTHER VERIFICATION REQUIRED',
)

# Provisional engineering weights (sum = 1.00 / 100%)
COMPONENT_WEIGHTS: dict[str, float] = {
    'VALIDATION': 0.25,
    'OCR': 0.20,
    'FORENSICS': 0.35,
    'BIOMETRICS': 0.20,
}

# Provisional risk bands (inclusive bounds on [0, 100])
RISK_BANDS: list[tuple[float, float, str]] = [
    (0.0, 19.99, 'LOW'),
    (20.0, 39.99, 'MODERATE'),
    (40.0, 69.99, 'HIGH'),
    (70.0, 100.0, 'CRITICAL'),
]

# Source module routes in the React screening workflow
SOURCE_ROUTES: dict[str, str] = {
    'VALIDATION': '/screening/validation',
    'OCR': '/screening/ocr',
    'FORENSICS': '/screening/tampering',
    'BIOMETRICS': '/screening/face-verification',
}

RISK_DISCLAIMER = (
    'Composite risk index is an explainable screening aid derived from available evidence. '
    'It is not a probability of fraud, proof of document forgery, or a final identity determination.'
)

WEIGHTING_LIMITATION = (
    'Component weights (Validation 25%, OCR 20%, Forensics 35%, Biometrics 20%) and '
    'classification bands are provisional engineering defaults, not statistically '
    'validated probabilities.'
)

# Minimum eligible component weight required before emitting a COMPLETE assessment
ALL_MODULES_COUNT = 4


def classify_risk_index(score: float | None) -> str:
    """Map a normalized [0, 100] risk index into its provisional classification band."""
    if score is None:
        return 'INSUFFICIENT_EVIDENCE'
    clamped = max(0.0, min(100.0, float(score)))
    for low, high, label in RISK_BANDS:
        if low <= clamped <= high:
            return label
    return 'CRITICAL' if clamped >= 70.0 else 'LOW'
