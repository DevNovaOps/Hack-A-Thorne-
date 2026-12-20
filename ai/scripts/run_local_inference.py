"""Standalone CLI runner for the independent VeriShield AI forensic engine (no Django required)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.src import get_device_info, get_model  # noqa: E402
from ai.src.preprocessing.image_loader import load_rgb_image_from_path  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description='Run independent AI forensic inference on an image.')
    parser.add_argument('--image', required=True, help='Path to JPEG or PNG image.')
    parser.add_argument('--model', default='trufor', help='Model name (trufor | catnet).')
    parser.add_argument('--out-dir', default='', help='Optional directory to save localization & reliability heatmaps.')
    args = parser.parse_args()

    print('Device info:', json.dumps(get_device_info()))
    adapter = get_model(args.model)
    rgb, fmt = load_rgb_image_from_path(args.image)
    pred = adapter.predict(rgb, source_format=fmt)

    summary = {
        'model_name': pred.model_name,
        'model_version': pred.model_version,
        'checkpoint_identifier': pred.checkpoint_identifier,
        'device': pred.device,
        'inference_time_ms': pred.inference_time_ms,
        'original_size': [pred.original_width, pred.original_height],
        'inference_size': [pred.input_width, pred.input_height],
        'manipulation_score': pred.manipulation_score,
        'assessment': pred.assessment,
        'region_count': len(pred.regions),
        'regions': pred.regions,
        'raw_metadata': pred.raw_metadata,
    }
    print(json.dumps(summary, indent=2))

    if args.out_dir:
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        loc_img = adapter.generate_localization_map(pred)
        rel_img = adapter.generate_reliability_map(pred)
        if loc_img is not None:
            cv2.imwrite(str(out_dir / 'localization_heatmap.png'), loc_img)
        if rel_img is not None:
            cv2.imwrite(str(out_dir / 'reliability_map.png'), rel_img)
        print(f'Saved visualizations to {out_dir}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
