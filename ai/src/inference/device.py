"""Device detection and memory hygiene helpers (CUDA auto-detect with safe CPU fallback)."""

from __future__ import annotations

import gc
import os
from typing import Any


def resolve_device(requested: str = 'auto') -> str:
    """Resolve 'auto' | 'cpu' | 'cuda' to an actually usable PyTorch device string."""
    pref = (requested or os.getenv('VERISHIELD_AI_DEVICE', 'auto')).strip().lower()
    if pref == 'cpu':
        return 'cpu'

    try:
        import torch
    except ImportError:
        return 'cpu'

    has_cuda = bool(torch.cuda.is_available())
    if pref.startswith('cuda'):
        if has_cuda:
            return 'cuda:0' if pref == 'cuda' else pref
        return 'cpu'

    return 'cuda:0' if has_cuda else 'cpu'


def get_device_info() -> dict[str, Any]:
    """Return honest runtime hardware/PyTorch status without raising when torch is absent."""
    info: dict[str, Any] = {
        'torch_installed': False,
        'torch_version': None,
        'cuda_available': False,
        'cuda_version': None,
        'device_name': 'CPU',
        'vram_total_mb': None,
    }
    try:
        import torch

        info['torch_installed'] = True
        info['torch_version'] = torch.__version__
        info['cuda_available'] = bool(torch.cuda.is_available())
        info['cuda_version'] = torch.version.cuda
        if info['cuda_available']:
            props = torch.cuda.get_device_properties(0)
            info['device_name'] = props.name
            info['vram_total_mb'] = round(props.total_memory / (1024 * 1024), 1)
    except ImportError:
        pass
    return info


def release_device_cache() -> None:
    """Reclaim temporary Python/CUDA allocations after inference or failure."""
    gc.collect()
    try:
        import torch

        if torch.cuda.is_available():
            torch.cuda.empty_cache()
    except ImportError:
        pass
