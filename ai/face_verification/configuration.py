"""Configuration, model registry metadata, SHA-256 hashes, and threshold settings."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

AI_FACE_ROOT = Path(__file__).resolve().parent
WEIGHTS_DIR = AI_FACE_ROOT / 'weights'

YUNET_MODEL_NAME = 'face_detection_yunet_2023mar'
YUNET_MODEL_VERSION = '2023mar'
YUNET_LICENSE = 'MIT (OpenCV Zoo)'
YUNET_FILENAME = 'face_detection_yunet_2023mar.onnx'
YUNET_SHA256 = '8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4'
YUNET_URL = 'https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx'

SFACE_MODEL_NAME = 'face_recognition_sface_2021dec'
SFACE_MODEL_VERSION = '2021dec'
SFACE_LICENSE = 'Apache-2.0 (OpenCV Zoo)'
SFACE_FILENAME = 'face_recognition_sface_2021dec.onnx'
SFACE_SHA256 = '0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79'
SFACE_URL = 'https://media.githubusercontent.com/media/opencv/opencv_zoo/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx'

MINIFASNET_MODEL_NAME = 'minifasnet_v2_2.7_80x80'
MINIFASNET_MODEL_VERSION = '2.7_80x80'
MINIFASNET_LICENSE = 'Apache-2.0 (minivision-ai/Silent-Face-Anti-Spoofing)'
MINIFASNET_FILENAME = '2.7_80x80_MiniFASNetV2.pth'
MINIFASNET_SHA256 = 'a5eb02e1843f19b5386b953cc4c9f011c3f985d0ee2bb9819eea9a142099bec0'
MINIFASNET_URL = 'https://raw.githubusercontent.com/minivision-ai/Silent-Face-Anti-Spoofing/master/resources/anti_spoof_models/2.7_80x80_MiniFASNetV2.pth'

# OpenCV Zoo publishes cosine >= 0.363 on LFW (1:1 controlled photos).
# Document-portrait-to-live-selfie thresholds are NOT yet calibrated on an authorized ID dataset,
# so threshold_calibrated defaults to False and borderline/uncalibrated cases report INCONCLUSIVE.
DEFAULT_THRESHOLD_VERSION = 'sface-cosine-exp-0.1-uncalibrated'


@dataclass(frozen=True)
class FaceEngineConfig:
    yunet_path: Path = WEIGHTS_DIR / YUNET_FILENAME
    sface_path: Path = WEIGHTS_DIR / SFACE_FILENAME
    liveness_path: Path = WEIGHTS_DIR / MINIFASNET_FILENAME

    # Detection parameters
    detect_score_threshold: float = 0.65
    detect_nms_threshold: float = 0.30
    max_input_dim: int = 1600
    # Preserve higher native resolution for document scans containing small passport portraits
    max_document_input_dim: int = 2400

    # Quality thresholds (two-tier: soft = DEGRADED/usable with review, severe = UNUSABLE)
    min_face_size_px: int = 48
    severe_min_face_size_px: int = 32
    min_sharpness_laplacian: float = 45.0
    severe_min_sharpness_laplacian: float = 15.0
    min_brightness: float = 45.0
    severe_min_brightness: float = 25.0
    max_brightness: float = 215.0
    severe_max_brightness: float = 240.0
    max_overexposed_ratio: float = 0.20
    severe_overexposed_ratio: float = 0.60
    max_underexposed_ratio: float = 0.25
    severe_underexposed_ratio: float = 0.60
    max_yaw_ratio: float = 0.42
    severe_max_yaw_ratio: float = 0.65

    # Similarity thresholds (cosine in [-1, 1]; NOT a probability of identity!)
    cosine_match_threshold: float = 0.40
    cosine_no_match_threshold: float = 0.25
    threshold_version: str = DEFAULT_THRESHOLD_VERSION
    threshold_calibrated: bool = False

    # Liveness parameters
    liveness_live_threshold: float = 0.65
    liveness_spoof_threshold: float = 0.65

    @classmethod
    def from_env(cls) -> 'FaceEngineConfig':
        calibrated = os.getenv('VERISHIELD_FACE_THRESHOLD_CALIBRATED', 'false').lower() == 'true'
        default_version = 'sface-cosine-custom-calibrated' if calibrated else DEFAULT_THRESHOLD_VERSION
        return cls(
            yunet_path=Path(os.getenv('VERISHIELD_YUNET_PATH', str(WEIGHTS_DIR / YUNET_FILENAME))),
            sface_path=Path(os.getenv('VERISHIELD_SFACE_PATH', str(WEIGHTS_DIR / SFACE_FILENAME))),
            liveness_path=Path(os.getenv('VERISHIELD_LIVENESS_PATH', str(WEIGHTS_DIR / MINIFASNET_FILENAME))),
            cosine_match_threshold=float(os.getenv('VERISHIELD_FACE_MATCH_THRESHOLD', '0.40')),
            cosine_no_match_threshold=float(os.getenv('VERISHIELD_FACE_NO_MATCH_THRESHOLD', '0.25')),
            threshold_version=os.getenv('VERISHIELD_FACE_THRESHOLD_VERSION', default_version).strip() or default_version,
            threshold_calibrated=calibrated,
        )
