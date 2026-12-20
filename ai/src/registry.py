"""Thread-safe model registry and YAML config loader for the independent AI forensic engine."""

from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Any

import yaml

from .adapters.catnet_adapter import CatNetAdapter
from .adapters.trufor_adapter import TruForAdapter
from .base import BaseForensicModel
from .errors import ModelUnavailableError

AI_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = AI_ROOT / 'configs' / 'models.yaml'
LOCAL_CONFIG_PATH = AI_ROOT / 'configs' / 'local.yaml'

_MODEL_CACHE: dict[str, BaseForensicModel] = {}
_CACHE_LOCK = threading.Lock()


def load_engine_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Load default models.yaml merged with optional git-ignored local.yaml."""
    base_path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    data: dict[str, Any] = {}
    if base_path.is_file():
        data = yaml.safe_load(base_path.read_text(encoding='utf-8')) or {}
    if not config_path and LOCAL_CONFIG_PATH.is_file():
        override = yaml.safe_load(LOCAL_CONFIG_PATH.read_text(encoding='utf-8')) or {}
        if isinstance(override.get('engine'), dict):
            data.setdefault('engine', {}).update(override['engine'])
        if isinstance(override.get('models'), dict):
            for k, v in override['models'].items():
                if isinstance(v, dict):
                    data.setdefault('models', {}).setdefault(k, {}).update(v)
    return data


def _build_adapter(model_name: str, cfg: dict[str, Any]) -> BaseForensicModel:
    eng = cfg.get('engine') or {}
    models = cfg.get('models') or {}
    key = model_name.strip().lower()
    mcfg = models.get(key) or {}

    if key == 'trufor':
        weights = mcfg.get('weights_path') or (
            str(AI_ROOT / mcfg['weights_relpath']) if mcfg.get('weights_relpath') else None
        )
        config_file = mcfg.get('config_path') or (
            str(AI_ROOT / mcfg['config_relpath']) if mcfg.get('config_relpath') else None
        )
        return TruForAdapter(
            weights_path=weights,
            config_path=config_file,
            device=os.getenv('VERISHIELD_AI_DEVICE') or eng.get('device', 'auto'),
            max_image_dim=int(eng.get('max_image_dim', 1600)),
            anomaly_score_threshold=float(eng.get('anomaly_score_threshold', 0.50)),
            region_prob_threshold=float(eng.get('region_prob_threshold', 0.50)),
            region_min_area_ratio=float(eng.get('region_min_area_ratio', 0.002)),
            max_regions=int(eng.get('max_regions', 10)),
            cpu_fallback_on_oom=bool(eng.get('cpu_fallback_on_oom', True)),
            expected_md5=str(mcfg.get('expected_md5') or ''),
        )

    if key == 'catnet':
        weights = mcfg.get('weights_path') or (
            str(AI_ROOT / mcfg['weights_relpath']) if mcfg.get('weights_relpath') else None
        )
        return CatNetAdapter(weights_path=weights)

    raise ModelUnavailableError(f'Unknown AI forensic model: {model_name}')


def get_model(model_name: str | None = None, *, config_path: str | Path | None = None) -> BaseForensicModel:
    """Return a cached singleton model adapter instance for single-load-per-process efficiency."""
    cfg = load_engine_config(config_path)
    selected = (
        model_name
        or os.getenv('VERISHIELD_AI_DEFAULT_MODEL')
        or (cfg.get('engine') or {}).get('default_model')
        or 'trufor'
    ).strip().lower()

    if selected in _MODEL_CACHE:
        return _MODEL_CACHE[selected]

    with _CACHE_LOCK:
        if selected not in _MODEL_CACHE:
            _MODEL_CACHE[selected] = _build_adapter(selected, cfg)
        return _MODEL_CACHE[selected]


def list_models(config_path: str | Path | None = None) -> list[dict[str, Any]]:
    """Return honest availability, license, and blocker status for all registered models."""
    cfg = load_engine_config(config_path)
    out = []
    for name in ('trufor', 'catnet'):
        adapter = get_model(name, config_path=config_path)
        out.append(adapter.get_model_metadata().to_dict())
    return out


def clear_model_cache() -> None:
    """Clear cached model instances (primarily for isolated unit tests)."""
    with _CACHE_LOCK:
        _MODEL_CACHE.clear()
