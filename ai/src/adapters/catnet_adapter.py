"""CAT-Net v2 adapter stub transparently documenting current Windows/Python 3.11 blockers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from ..base import BaseForensicModel, ForensicPrediction, ModelMetadata
from ..errors import ModelUnavailableError

AI_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_WEIGHTS_PATH = AI_ROOT / 'models' / 'catnet' / 'weights' / 'CAT_full_v2.pth.tar'


class CatNetAdapter(BaseForensicModel):
    """Conforms to BaseForensicModel; never fabricates predictions while upstream blockers apply."""

    MODEL_NAME = 'catnet'
    MODEL_DISPLAY_NAME = 'CAT-Net v2 (JPEG Compression Artifact Tracing)'
    MODEL_VERSION = '2.0-ijcv2022'
    LICENSE = 'Code: Apache-2.0; Weights & datasets: CC-BY 4.0 (attribution required; third-party image copyrights apply)'
    CITATION = (
        'Kwon et al., Learning JPEG Compression Artifacts for Image Manipulation Detection '
        'and Localization, IJCV 2022.'
    )
    BLOCKER = (
        'Upstream mjkwon2021/CAT-Net pins legacy Python 3.6, torch==1.1.0, torchvision==0.3.0, '
        'torch_dct, and native C extension jpegio (libjpeg), which cannot build cleanly on Windows '
        'Python 3.11 without a separate legacy Linux/Conda microservice.'
    )

    def __init__(self, *, weights_path: str | Path | None = None, **_: Any) -> None:
        self.weights_path = Path(weights_path or DEFAULT_WEIGHTS_PATH)

    def load_model(self) -> None:
        raise ModelUnavailableError(f'CAT-Net v2 is unavailable in this environment. {self.BLOCKER}')

    def preprocess(self, image_rgb: np.ndarray) -> Any:
        raise ModelUnavailableError(f'CAT-Net v2 is unavailable in this environment. {self.BLOCKER}')

    def predict(self, image_rgb: np.ndarray, *, source_format: str = 'JPEG', page: int = 1) -> ForensicPrediction:
        raise ModelUnavailableError(f'CAT-Net v2 is unavailable in this environment. {self.BLOCKER}')

    def generate_localization_map(self, prediction: ForensicPrediction) -> np.ndarray | None:
        return None

    def generate_reliability_map(self, prediction: ForensicPrediction) -> np.ndarray | None:
        return None

    def get_model_metadata(self) -> ModelMetadata:
        return ModelMetadata(
            name=self.MODEL_NAME,
            display_name=self.MODEL_DISPLAY_NAME,
            version=self.MODEL_VERSION,
            license=self.LICENSE,
            commercial_use_allowed=True,
            supported_formats=['JPEG'],
            checkpoint_path=str(self.weights_path),
            checkpoint_available=self.weights_path.is_file(),
            device='unavailable',
            enabled=False,
            blocker=self.BLOCKER,
            citation=self.CITATION,
        )
