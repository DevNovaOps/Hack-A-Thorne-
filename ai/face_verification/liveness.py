"""Presentation-attack detection (liveness) using Apache-2.0 MiniFASNetV2.

Strict anti-overclaim rules:
  - A static uploaded image CANNOT establish genuine liveness; ALWAYS returns LIVENESS_NOT_VERIFIED.
  - Even for a single webcam frame, single-frame passive PAD is advisory evidence only —
    never claimed as infallible proof of physical presence.
  - Distinguishes: LIVE_EVIDENCE, PRINT_ATTACK_SUSPECTED, SCREEN_REPLAY_SUSPECTED,
    LIVENESS_REVIEW, LIVENESS_NOT_VERIFIED, LIVENESS_UNAVAILABLE.
"""

from __future__ import annotations

import importlib.util
import threading
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .configuration import (
    MINIFASNET_LICENSE,
    MINIFASNET_MODEL_NAME,
    MINIFASNET_MODEL_VERSION,
    MINIFASNET_SHA256,
    FaceEngineConfig,
)
from .detector import sha256_file

VENDOR_MINIFASNET = Path(__file__).resolve().parent / 'vendor' / 'MiniFASNet.py'


def _crop_with_scale(bgr_image: np.ndarray, bbox: list[int], scale: float = 2.7, out_size: int = 80) -> np.ndarray:
    """Official Silent-Face-Anti-Spoofing center-expanded crop (80x80 BGR)."""
    src_h, src_w = bgr_image.shape[:2]
    x1, y1, x2, y2 = [float(v) for v in bbox]
    bw, bh = max(1.0, x2 - x1), max(1.0, y2 - y1)
    s = min((src_h - 1) / bh, min((src_w - 1) / bw, scale))
    new_w, new_h = bw * s, bh * s
    cx, cy = x1 + bw * 0.5, y1 + bh * 0.5
    lx = max(0, int(round(cx - new_w * 0.5)))
    ty = max(0, int(round(cy - new_h * 0.5)))
    rx = min(src_w, int(round(cx + new_w * 0.5)))
    by = min(src_h, int(round(cy + new_h * 0.5)))
    crop = bgr_image[ty:by, lx:rx]
    if crop.size == 0:
        crop = bgr_image
    return cv2.resize(crop, (out_size, out_size), interpolation=cv2.INTER_AREA)


class MiniFASNetLivenessAssessor:
    """Lazy-loaded Apache-2.0 MiniFASNetV2 passive presentation-attack detector."""

    def __init__(self, cfg: FaceEngineConfig | None = None, *, verify_checksum: bool = True) -> None:
        self.cfg = cfg or FaceEngineConfig()
        self.verify_checksum = verify_checksum
        self._model = None
        self._lock = threading.Lock()

    def is_available(self) -> bool:
        if not (self.cfg.liveness_path.is_file() and VENDOR_MINIFASNET.is_file()):
            return False
        try:
            import torch  # noqa: F401
            return True
        except ImportError:
            return False

    def load(self) -> None:
        if self._model is not None:
            return
        with self._lock:
            if self._model is not None:
                return
            import torch

            if not self.cfg.liveness_path.is_file():
                raise FileNotFoundError(f'MiniFASNetV2 checkpoint missing at {self.cfg.liveness_path}')
            if self.verify_checksum:
                digest = sha256_file(self.cfg.liveness_path)
                if digest.lower() != MINIFASNET_SHA256:
                    raise RuntimeError(f'MiniFASNetV2 SHA-256 mismatch: {digest}')

            spec = importlib.util.spec_from_file_location('_verishield_minifasnet', str(VENDOR_MINIFASNET))
            if spec is None or spec.loader is None:
                raise RuntimeError('Unable to load MiniFASNet architecture module.')
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)

            # 80x80 input yields 5x5 feature map before conv6_kernel
            net = mod.MiniFASNetV2(conv6_kernel=(5, 5), num_classes=3)
            try:
                state = torch.load(str(self.cfg.liveness_path), map_location='cpu', weights_only=False)
            except TypeError:
                state = torch.load(str(self.cfg.liveness_path), map_location='cpu')
            cleaned = {k.replace('module.', '', 1): v for k, v in state.items()}
            net.load_state_dict(cleaned)
            net.eval()
            self._model = net

    def assess(
        self,
        bgr_image: np.ndarray,
        face_info: dict[str, Any] | None,
        *,
        capture_source: str = 'upload',
    ) -> dict[str, Any]:
        """Run honest presentation-attack assessment based on capture source and model readiness."""
        src = (capture_source or 'upload').strip().lower()
        if src != 'camera':
            return {
                'status': 'LIVENESS_NOT_VERIFIED',
                'advisory_only': True,
                'validated_liveness': False,
                'model_name': MINIFASNET_MODEL_NAME,
                'model_version': MINIFASNET_MODEL_VERSION,
                'license': MINIFASNET_LICENSE,
                'capture_source': src,
                'scores': None,
                'explanation': (
                    'Static uploaded images cannot establish genuine liveness. '
                    'Use live camera capture with explicit consent for passive anti-spoofing assessment.'
                ),
            }

        if face_info is None:
            return {
                'status': 'INSUFFICIENT_EVIDENCE',
                'advisory_only': True,
                'validated_liveness': False,
                'model_name': MINIFASNET_MODEL_NAME,
                'model_version': MINIFASNET_MODEL_VERSION,
                'license': MINIFASNET_LICENSE,
                'capture_source': src,
                'scores': None,
                'explanation': 'No selfie face detected for presentation-attack analysis.',
            }

        if not self.is_available():
            return {
                'status': 'LIVENESS_UNAVAILABLE',
                'advisory_only': True,
                'validated_liveness': False,
                'model_name': MINIFASNET_MODEL_NAME,
                'model_version': MINIFASNET_MODEL_VERSION,
                'license': MINIFASNET_LICENSE,
                'capture_source': src,
                'scores': None,
                'explanation': (
                    'MiniFASNetV2 weights or PyTorch runtime are unavailable. '
                    'Run "python ai/scripts/download_face_models.py" to enable passive anti-spoofing.'
                ),
            }

        import torch
        import torch.nn.functional as F

        self.load()
        crop = _crop_with_scale(bgr_image, face_info['bbox'], scale=2.7, out_size=80)
        # Official Silent-Face-Anti-Spoofing feeds raw [0..255] float32 CHW BGR tensor
        tensor = torch.from_numpy(np.transpose(crop.astype(np.float32), (2, 0, 1))).unsqueeze(0)
        with self._lock, torch.no_grad():
            logits = self._model(tensor)
            probs = F.softmax(logits, dim=1)[0].cpu().numpy().tolist()

        # Silent-Face 3-class convention: 0=paper/print spoof, 1=real live, 2=screen/other spoof
        p_print, p_live, p_screen = float(probs[0]), float(probs[1]), float(probs[2])
        scores = {
            'print_spoof_logit_prob': round(p_print, 4),
            'live_logit_prob': round(p_live, 4),
            'screen_replay_logit_prob': round(p_screen, 4),
        }

        if p_live >= self.cfg.liveness_live_threshold:
            status = 'LIVE_EVIDENCE'
            explanation = (
                'Passive single-frame MiniFASNetV2 detected live-capture texture cues '
                '(advisory only; does not replace officer judgment or active challenge-response).'
            )
        elif p_print >= self.cfg.liveness_spoof_threshold and p_print >= p_screen:
            status = 'PRINT_ATTACK_SUSPECTED'
            explanation = 'Passive PAD flagged potential printed photograph cues; manual review required.'
        elif p_screen >= self.cfg.liveness_spoof_threshold:
            status = 'SCREEN_REPLAY_SUSPECTED'
            explanation = 'Passive PAD flagged potential screen replay cues; manual review required.'
        else:
            status = 'LIVENESS_REVIEW'
            explanation = 'Passive anti-spoofing output is inconclusive; manual review recommended.'

        return {
            'status': status,
            'advisory_only': True,
            'validated_liveness': False,
            'model_name': MINIFASNET_MODEL_NAME,
            'model_version': MINIFASNET_MODEL_VERSION,
            'license': MINIFASNET_LICENSE,
            'capture_source': src,
            'scores': scores,
            'explanation': explanation,
        }

    def metadata(self) -> dict[str, Any]:
        return {
            'name': MINIFASNET_MODEL_NAME,
            'version': MINIFASNET_MODEL_VERSION,
            'license': MINIFASNET_LICENSE,
            'available': self.is_available(),
            'sha256': MINIFASNET_SHA256,
        }
