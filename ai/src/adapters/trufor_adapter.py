"""TruFor forensic model adapter implementing BaseForensicModel.

Upstream license notice:
  TruFor (GRIP-UNINA, CVPR 2023) is restricted to informational, academic, and
  nonprofit purposes ONLY. Commercial/industrial use requires separate permission.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import os
import sys
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from ..base import BaseForensicModel, ForensicPrediction, ModelMetadata
from ..errors import (
    CheckpointIntegrityError,
    CheckpointMissingError,
    DependencyMissingError,
    InferenceExecutionError,
    UnsupportedFormatError,
)
from ..inference.device import release_device_cache, resolve_device
from ..localization.regions import extract_anomaly_regions
from ..postprocessing.physical_damage import (
    assess_physical_damage_and_quality,
    summarize_reliability_and_recommendation,
)
from ..postprocessing.visuals import render_localization_heatmap, render_reliability_heatmap
from ..preprocessing.image_loader import (
    SUPPORTED_IMAGE_FORMATS,
    normalize_format_label,
    resize_for_inference,
    validate_rgb_array,
)

AI_ROOT = Path(__file__).resolve().parents[2]
TRUFOR_SRC_DIR = AI_ROOT / 'models' / 'trufor' / 'src'
DEFAULT_WEIGHTS_PATH = AI_ROOT / 'models' / 'trufor' / 'weights' / 'trufor.pth.tar'
DEFAULT_CONFIG_PATH = TRUFOR_SRC_DIR / 'trufor.yaml'


def compute_file_md5(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.md5()
    with open(path, 'rb') as fh:
        while chunk := fh.read(chunk_size):
            h.update(chunk)
    return h.hexdigest()


class TruForAdapter(BaseForensicModel):
    """Independent PyTorch adapter for official TruFor (Noiseprint++ & RGB CMX Fusion)."""

    MODEL_NAME = 'trufor'
    MODEL_DISPLAY_NAME = 'TruFor (Noiseprint++ & RGB CMX Fusion)'
    MODEL_VERSION = '1.0-cvpr2023'
    LICENSE = 'GRIP-UNINA Custom License (informational, academic, and nonprofit use only; commercial use prohibited)'
    CITATION = (
        'Guillaro et al., TruFor: Leveraging All-Round Clues for Trustworthy Image Forgery '
        'Detection and Localization, CVPR 2023.'
    )

    def __init__(
        self,
        *,
        weights_path: str | Path | None = None,
        config_path: str | Path | None = None,
        device: str = 'auto',
        max_image_dim: int = 1600,
        anomaly_score_threshold: float = 0.50,
        region_prob_threshold: float = 0.50,
        region_min_area_ratio: float = 0.002,
        max_regions: int = 10,
        cpu_fallback_on_oom: bool = True,
        expected_md5: str = '',
    ) -> None:
        env_weights = os.getenv('VERISHIELD_AI_TRUFOR_WEIGHTS', '').strip()
        self.weights_path = Path(weights_path or env_weights or DEFAULT_WEIGHTS_PATH)
        self.config_path = Path(config_path or DEFAULT_CONFIG_PATH)
        self.requested_device = device
        self.device = resolve_device(device)
        self.max_image_dim = int(max_image_dim)
        self.anomaly_score_threshold = float(anomaly_score_threshold)
        self.region_prob_threshold = float(region_prob_threshold)
        self.region_min_area_ratio = float(region_min_area_ratio)
        self.max_regions = int(max_regions)
        self.cpu_fallback_on_oom = bool(cpu_fallback_on_oom)
        self.expected_md5 = (expected_md5 or '').strip().lower()

        self._model = None
        self._lock = threading.Lock()
        self._trufor_modules: dict[str, Any] = {}
        self._checkpoint_md5 = ''
        self._checkpoint_identifier = ''

    def _ensure_dependencies(self):
        missing = []
        for mod in ('torch', 'torchvision', 'timm', 'yacs'):
            try:
                __import__(mod)
            except ImportError:
                missing.append(mod)
        if missing:
            raise DependencyMissingError(
                f'TruFor runtime dependencies missing: {", ".join(missing)}. '
                'Install packages listed in ai/requirements.txt.'
            )

    def _validate_checkpoint(self) -> None:
        if not self.weights_path.is_file():
            raise CheckpointMissingError(
                f'TruFor checkpoint not found at {self.weights_path}. '
                'Run "python ai/scripts/download_trufor.py" to obtain authorized weights.'
            )
        if not self._checkpoint_md5:
            self._checkpoint_md5 = compute_file_md5(self.weights_path)
        if self.expected_md5 and self._checkpoint_md5.lower() != self.expected_md5:
            raise CheckpointIntegrityError(
                f'TruFor checkpoint MD5 mismatch: expected {self.expected_md5}, got {self._checkpoint_md5}.'
            )
        self._checkpoint_identifier = f'{self.weights_path.name}:md5:{self._checkpoint_md5[:12]}'

    def _load_trufor_config_base(self):
        """Load TruFor's config.py under a unique module name to avoid colliding with host 'config' packages."""
        cfg_py = TRUFOR_SRC_DIR / 'config.py'
        spec = importlib.util.spec_from_file_location('_verishield_trufor_config', str(cfg_py))
        if spec is None or spec.loader is None:
            raise CheckpointMissingError(f'Unable to load TruFor config module at {cfg_py}.')
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod._C

    @contextlib.contextmanager
    def _trufor_module_scope(self):
        """Temporarily bind TruFor's internal 'models.*' namespace without colliding with host apps."""
        saved_models = {k: v for k, v in sys.modules.items() if k == 'models' or k.startswith('models.')}
        saved_path = list(sys.path)
        try:
            for k in list(saved_models.keys()):
                sys.modules.pop(k, None)
            sys.modules.update(self._trufor_modules)
            src_str = str(TRUFOR_SRC_DIR)
            if src_str in sys.path:
                sys.path.remove(src_str)
            sys.path.insert(0, src_str)
            yield
        finally:
            self._trufor_modules = {
                k: v for k, v in sys.modules.items() if k == 'models' or k.startswith('models.')
            }
            for k in list(self._trufor_modules.keys()):
                sys.modules.pop(k, None)
            sys.modules.update(saved_models)
            sys.path[:] = saved_path

    def _build_and_load(self, target_device: str) -> None:
        import torch
        from yacs.config import CfgNode

        if not self.config_path.is_file():
            raise CheckpointMissingError(f'TruFor architecture config missing at {self.config_path}.')

        base_cfg = self._load_trufor_config_base()

        # Isolate TruFor's top-level 'models' import so host apps (Django/FastAPI/etc.) never collide
        with self._trufor_module_scope():
            from models.cmx.builder_np_conf import myEncoderDecoder as TruForNet

            cfg: CfgNode = base_cfg.clone()
            cfg.defrost()
            cfg.merge_from_file(str(self.config_path))
            cfg.TEST.MODEL_FILE = str(self.weights_path)
            cfg.freeze()

            try:
                # weights_only=False required for official GRIP-UNINA checkpoint dict on PyTorch 2.6+
                checkpoint = torch.load(str(self.weights_path), map_location=torch.device(target_device), weights_only=False)
            except TypeError:
                checkpoint = torch.load(str(self.weights_path), map_location=torch.device(target_device))

            state_dict = checkpoint.get('state_dict', checkpoint)
            model = TruForNet(cfg=cfg)
            model.load_state_dict(state_dict)
            model.eval()
            model.to(target_device)

        self._model = model
        self.device = target_device

    def load_model(self) -> None:
        """Load TruFor weights once per process (thread-safe, no auto-download)."""
        if self._model is not None:
            return
        with self._lock:
            if self._model is not None:
                return
            self._ensure_dependencies()
            self._validate_checkpoint()
            target_device = resolve_device(self.requested_device)
            try:
                self._build_and_load(target_device)
            except RuntimeError as exc:
                if self.cpu_fallback_on_oom and target_device.startswith('cuda') and 'out of memory' in str(exc).lower():
                    release_device_cache()
                    self._build_and_load('cpu')
                else:
                    raise InferenceExecutionError(f'Failed to load TruFor model: {exc}') from exc

    def preprocess(self, image_rgb: np.ndarray) -> dict[str, Any]:
        """Validate RGB image, apply safe dimension cap, and build NCHW float32 tensor in [0,1]."""
        import torch

        validate_rgb_array(image_rgb)
        orig_h, orig_w = image_rgb.shape[:2]
        resized, scale = resize_for_inference(image_rgb, max_dim=self.max_image_dim)
        inf_h, inf_w = resized.shape[:2]
        tensor = torch.from_numpy(np.array(resized, dtype=np.uint8, copy=True)).permute(2, 0, 1).float().div(255.0).unsqueeze(0)
        return {
            'tensor': tensor,
            'original_size': (int(orig_w), int(orig_h)),
            'inference_size': (int(inf_w), int(inf_h)),
            'scale': float(scale),
        }

    def _run_forward(self, tensor, target_device: str):
        import torch
        from torch.nn import functional as F

        with self._lock, self._trufor_module_scope(), torch.no_grad():
            rgb = tensor.to(target_device)
            pred, conf, det, _ = self._model(rgb)
            pred_map = F.softmax(torch.squeeze(pred, 0), dim=0)[1].detach().cpu().numpy().astype(np.float32)
            conf_map = None
            if conf is not None:
                conf_map = torch.sigmoid(torch.squeeze(conf, 0))[0].detach().cpu().numpy().astype(np.float32)
            score = float(torch.sigmoid(det).item()) if det is not None else None
        return pred_map, conf_map, score

    def predict(
        self,
        image_rgb: np.ndarray,
        *,
        source_format: str = 'JPEG',
        page: int = 1,
        region_context: dict[str, Any] | None = None,
    ) -> ForensicPrediction:
        """Run genuine TruFor inference returning score, localization map, reliability map, and regions."""
        fmt = normalize_format_label(source_format)
        if fmt and fmt not in SUPPORTED_IMAGE_FORMATS:
            raise UnsupportedFormatError(f'TruFor does not support format: {fmt}')

        self.load_model()
        prep = self.preprocess(image_rgb)
        t0 = time.perf_counter()

        try:
            try:
                pred_map, conf_map, score = self._run_forward(prep['tensor'], self.device)
            except RuntimeError as exc:
                if (
                    self.cpu_fallback_on_oom
                    and self.device.startswith('cuda')
                    and 'out of memory' in str(exc).lower()
                ):
                    release_device_cache()
                    with self._lock:
                        self._model = self._model.to('cpu')
                        self.device = 'cpu'
                    pred_map, conf_map, score = self._run_forward(prep['tensor'], 'cpu')
                else:
                    raise
        except UnsupportedFormatError:
            raise
        except Exception as exc:
            release_device_cache()
            raise InferenceExecutionError(f'TruFor inference failed: {exc}') from exc

        elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
        orig_w, orig_h = prep['original_size']
        inf_w, inf_h = prep['inference_size']

        regions = extract_anomaly_regions(
            pred_map,
            reliability_map=conf_map,
            threshold=self.region_prob_threshold,
            min_area_ratio=self.region_min_area_ratio,
            max_regions=self.max_regions,
            page=page,
            original_size=(orig_w, orig_h),
        )

        if score is not None and score >= self.anomaly_score_threshold:
            assessment = 'POTENTIAL_ANOMALY'
        elif regions:
            assessment = 'NEEDS_REVIEW'
        else:
            assessment = 'NO_ANOMALY_DETECTED'

        # Separate explainable region-aware physical-damage & quality analysis (NEVER alters manipulation_score)
        physical_damage = assess_physical_damage_and_quality(image_rgb, region_context=region_context)
        reliability_bundle = summarize_reliability_and_recommendation(
            manipulation_score=score,
            reliability_map=conf_map,
            regions=regions,
            physical_damage=physical_damage,
            anomaly_threshold=self.anomaly_score_threshold,
            image_size=(orig_w, orig_h),
        )

        mean_reliability = float(conf_map.mean()) if conf_map is not None else None
        raw_meta = {
            'source_format': fmt or 'IMAGE',
            'page_num': int(page),
            'scale_factor': round(prep['scale'], 4),
            'anomaly_score_threshold': self.anomaly_score_threshold,
            'region_prob_threshold': self.region_prob_threshold,
            'map_mean': round(float(pred_map.mean()), 5),
            'map_max': round(float(pred_map.max()), 5),
            'mean_reliability': round(mean_reliability, 5) if mean_reliability is not None else None,
            'region_count': len(regions),
            'physical_damage': physical_damage,
            'model_reliability': reliability_bundle['model_reliability'],
            'reliability_limitations': reliability_bundle['reliability_limitations'],
            'manual_review_recommendation': reliability_bundle['manual_review_recommendation'],
            'interpretation_notice': reliability_bundle['interpretation_notice'],
            'score_calibration_notice': reliability_bundle['score_calibration_notice'],
            'commercial_use_allowed': False,
            'license': self.LICENSE,
            'disclaimer': (
                'TruFor outputs uncalibrated statistical manipulation indicators trained on natural/synthetic imagery. '
                'Highlighted regions are model attention outputs, not proof of forgery or portrait replacement. '
                'Manual officer review is required.'
            ),
        }

        release_device_cache()
        return ForensicPrediction(
            model_name=self.MODEL_NAME,
            model_version=self.MODEL_VERSION,
            checkpoint_identifier=self._checkpoint_identifier,
            device=self.device,
            inference_time_ms=elapsed_ms,
            input_width=inf_w,
            input_height=inf_h,
            original_width=orig_w,
            original_height=orig_h,
            manipulation_score=round(score, 5) if score is not None else None,
            localization_prob_map=pred_map,
            reliability_prob_map=conf_map,
            regions=regions,
            status='COMPLETED',
            assessment=assessment,
            raw_metadata=raw_meta,
        )

    def generate_localization_map(self, prediction: ForensicPrediction) -> np.ndarray | None:
        if prediction.localization_prob_map is None:
            return None
        return render_localization_heatmap(
            prediction.localization_prob_map,
            target_size=(prediction.original_width, prediction.original_height),
            regions=prediction.regions,
        )

    def generate_reliability_map(self, prediction: ForensicPrediction) -> np.ndarray | None:
        if prediction.reliability_prob_map is None:
            return None
        return render_reliability_heatmap(
            prediction.reliability_prob_map,
            target_size=(prediction.original_width, prediction.original_height),
        )

    def get_model_metadata(self) -> ModelMetadata:
        available = self.weights_path.is_file()
        md5_val = self._checkpoint_md5
        if available and not md5_val:
            try:
                md5_val = compute_file_md5(self.weights_path)
                self._checkpoint_md5 = md5_val
            except OSError:
                md5_val = ''
        return ModelMetadata(
            name=self.MODEL_NAME,
            display_name=self.MODEL_DISPLAY_NAME,
            version=self.MODEL_VERSION,
            license=self.LICENSE,
            commercial_use_allowed=False,
            supported_formats=['JPEG', 'PNG', 'PDF_RENDERED_PAGE'],
            checkpoint_path=str(self.weights_path),
            checkpoint_available=available,
            checkpoint_md5=md5_val,
            device=self.device,
            enabled=True,
            blocker='',
            citation=self.CITATION,
        )
