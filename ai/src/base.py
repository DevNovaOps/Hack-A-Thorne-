"""Common interface and standardized dataclasses for independent AI forensic models."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class ModelMetadata:
    """Static and runtime metadata describing an AI forensic model adapter."""

    name: str
    display_name: str
    version: str
    license: str
    commercial_use_allowed: bool
    supported_formats: list[str]
    checkpoint_path: str
    checkpoint_available: bool
    checkpoint_md5: str = ''
    device: str = 'cpu'
    enabled: bool = True
    blocker: str = ''
    citation: str = ''

    def to_dict(self) -> dict[str, Any]:
        return {
            'name': self.name,
            'display_name': self.display_name,
            'version': self.version,
            'license': self.license,
            'commercial_use_allowed': self.commercial_use_allowed,
            'supported_formats': list(self.supported_formats),
            'checkpoint_path': self.checkpoint_path,
            'checkpoint_available': self.checkpoint_available,
            'checkpoint_md5': self.checkpoint_md5,
            'device': self.device,
            'enabled': self.enabled,
            'blocker': self.blocker,
            'citation': self.citation,
        }


@dataclass
class ForensicPrediction:
    """Structured raw + derived output from a single AI forensic inference pass."""

    model_name: str
    model_version: str
    checkpoint_identifier: str
    device: str
    inference_time_ms: int
    input_width: int
    input_height: int
    original_width: int
    original_height: int
    manipulation_score: float | None
    localization_prob_map: np.ndarray | None
    reliability_prob_map: np.ndarray | None
    regions: list[dict[str, Any]] = field(default_factory=list)
    status: str = 'COMPLETED'
    assessment: str = 'NEEDS_REVIEW'
    raw_metadata: dict[str, Any] = field(default_factory=dict)


class BaseForensicModel(ABC):
    """Abstract base interface implemented by every forensic AI model adapter."""

    @abstractmethod
    def load_model(self) -> None:
        """Load model weights into memory once per process (no auto-download)."""

    @abstractmethod
    def preprocess(self, image_rgb: np.ndarray) -> Any:
        """Validate and transform an RGB uint8 HxWx3 image into model input tensors."""

    @abstractmethod
    def predict(self, image_rgb: np.ndarray, *, source_format: str = 'JPEG') -> ForensicPrediction:
        """Execute end-to-end forensic inference and return a structured ForensicPrediction."""

    @abstractmethod
    def generate_localization_map(self, prediction: ForensicPrediction) -> np.ndarray | None:
        """Render the pixel-level manipulation probability map as a BGR uint8 heatmap image."""

    @abstractmethod
    def generate_reliability_map(self, prediction: ForensicPrediction) -> np.ndarray | None:
        """Render the pixel-level reliability/confidence map as a BGR uint8 heatmap image."""

    @abstractmethod
    def get_model_metadata(self) -> ModelMetadata:
        """Return model identity, license, checkpoint readiness, and runtime device metadata."""
