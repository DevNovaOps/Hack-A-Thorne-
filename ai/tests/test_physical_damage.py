"""Regression tests for explainable physical-damage, image-quality, and TruFor contextualization."""

from __future__ import annotations

import io
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.src.adapters.trufor_adapter import TruForAdapter  # noqa: E402
from ai.src.postprocessing.physical_damage import (  # noqa: E402
    assess_physical_damage_and_quality,
    summarize_reliability_and_recommendation,
)


def _make_clean_card(w: int = 768, h: int = 512, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    base = np.full((h, w, 3), (228, 233, 239), dtype=np.uint8)
    noise = rng.integers(-4, 5, size=(h, w, 3), dtype=np.int16)
    base = np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    # Soft synthetic portrait rectangle (natural-like smooth gradient)
    for y in range(130, 340):
        for x in range(55, 225):
            base[y, x] = (
                int(160 + (y - 130) * 0.2),
                int(140 + (x - 55) * 0.15),
                int(130 + ((x + y) % 12)),
            )
    img = Image.fromarray(base)
    draw = ImageDraw.Draw(img)
    draw.rectangle((28, 28, w - 28, h - 28), outline=(50, 75, 115), width=3)
    draw.text((260, 70), 'IDENTITY DOCUMENT SAMPLE', fill=(30, 45, 75))
    draw.text((260, 140), 'SURNAME: SAMPLE', fill=(35, 35, 45))
    draw.text((260, 185), 'GIVEN NAMES: ALEX', fill=(35, 35, 45))
    draw.text((260, 230), 'DOB: 01/01/1990', fill=(35, 35, 45))
    draw.text((260, 275), 'DOC NO: D1234567', fill=(35, 35, 45))
    return np.asarray(img, dtype=np.uint8)


def _add_fold_creases(rgb: np.ndarray) -> np.ndarray:
    out = rgb.astype(np.float32).copy()
    h, w = out.shape[:2]
    # Add diagonal crease shadow/highlight ribbons simulating physical folding
    yy, xx = np.mgrid[0:h, 0:w]
    d1 = np.abs((yy - h * 0.15) - 0.65 * (xx - w * 0.1))
    d2 = np.abs((yy - h * 0.85) + 0.55 * (xx - w * 0.1))
    out -= np.exp(-(d1 ** 2) / 10.0)[..., None] * 48.0
    out += np.exp(-((d1 - 4.0) ** 2) / 8.0)[..., None] * 28.0
    out -= np.exp(-(d2 ** 2) / 10.0)[..., None] * 42.0
    return np.clip(out, 0, 255).astype(np.uint8)


def _add_tear_corner(rgb: np.ndarray) -> np.ndarray:
    out = rgb.copy()
    h, w = out.shape[:2]
    # Place on white canvas with a jagged missing upper-right corner
    canvas = np.full((h + 40, w + 40, 3), 255, dtype=np.uint8)
    canvas[20:20 + h, 20:20 + w] = out
    pts = np.array(
        [[w - 110, 20], [w + 20, 20], [w + 20, 175], [w - 15, 130], [w - 50, 95], [w - 85, 60]],
        dtype=np.int32,
    )
    cv2.fillPoly(canvas, [pts], (255, 255, 255))
    return canvas


def _add_blur_and_compression(rgb: np.ndarray) -> np.ndarray:
    blurred = cv2.GaussianBlur(rgb, (13, 13), 4.0)
    buf = io.BytesIO()
    Image.fromarray(blurred).save(buf, format='JPEG', quality=18)
    buf.seek(0)
    return np.asarray(Image.open(buf).convert('RGB'), dtype=np.uint8)


def _add_portrait_replacement(rgb: np.ndarray, seed: int = 99) -> np.ndarray:
    rng = np.random.default_rng(seed)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format='JPEG', quality=40)
    buf.seek(0)
    out = np.asarray(Image.open(buf).convert('RGB')).copy()
    patch = rng.integers(25, 235, size=(210, 170, 3), dtype=np.uint8)
    out[130:340, 55:225] = patch
    buf2 = io.BytesIO()
    Image.fromarray(out).save(buf2, format='JPEG', quality=98)
    buf2.seek(0)
    return np.asarray(Image.open(buf2).convert('RGB'), dtype=np.uint8)


def _add_text_manipulation(rgb: np.ndarray) -> np.ndarray:
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format='JPEG', quality=38)
    buf.seek(0)
    img = Image.open(buf).convert('RGB')
    draw = ImageDraw.Draw(img)
    # Crisp re-drawn pasted region altering DOB text
    draw.rectangle((255, 224, 480, 256), fill=(252, 252, 252))
    draw.text((260, 230), 'DOB: 09/09/1999', fill=(10, 10, 10))
    buf2 = io.BytesIO()
    img.save(buf2, format='JPEG', quality=98)
    buf2.seek(0)
    return np.asarray(Image.open(buf2).convert('RGB'), dtype=np.uint8)


class TestPhysicalDamageAndQuality(unittest.TestCase):
    def test_undamaged_genuine_document(self):
        clean = _make_clean_card()
        res = assess_physical_damage_and_quality(clean)
        self.assertEqual(res['details']['tears_and_missing_regions']['detected'], False)
        self.assertEqual(res['details']['blur_and_quality']['blur_level'], 'SHARP')
        self.assertIn('separate', res['disclaimer'].lower())

    def test_folded_and_creased_genuine_document(self):
        creased = _add_fold_creases(_make_clean_card())
        res = assess_physical_damage_and_quality(creased)
        self.assertTrue(res['details']['creases_and_folds']['detected'], res['details']['creases_and_folds'])
        self.assertTrue(res['damage_detected'])
        self.assertGreaterEqual(res['details']['creases_and_folds']['line_count'], 1)

    def test_torn_document_image(self):
        torn = _add_tear_corner(_make_clean_card())
        res = assess_physical_damage_and_quality(torn)
        self.assertTrue(res['details']['tears_and_missing_regions']['detected'], res['details']['tears_and_missing_regions'])
        self.assertTrue(res['damage_detected'])

    def test_blurred_and_compressed_document(self):
        degraded = _add_blur_and_compression(_make_clean_card())
        res = assess_physical_damage_and_quality(degraded)
        self.assertEqual(res['details']['blur_and_quality']['blur_level'], 'BLURRY')
        self.assertTrue(len(res['image_quality_limitations']) >= 1)

    def test_damage_never_auto_labels_forged_and_score_is_uncalibrated(self):
        creased = _add_fold_creases(_make_clean_card())
        damage = assess_physical_damage_and_quality(creased)
        fake_rel = np.full((100, 100), 0.55, dtype=np.float32)
        summary = summarize_reliability_and_recommendation(
            manipulation_score=0.62,
            reliability_map=fake_rel,
            regions=[{'mean_reliability': 0.52}],
            physical_damage=damage,
        )
        self.assertEqual(summary['manual_review_recommendation']['code'], 'MANUAL_REVIEW_DAMAGE_OR_QUALITY_CAUTION')
        self.assertTrue(summary['manual_review_recommendation']['requires_human_decision'])
        self.assertIn('uncalibrated', summary['score_calibration_notice'].lower())

    def test_trufor_real_inference_and_damaged_fpr_measurement(self):
        adapter = TruForAdapter(device='cpu')
        if not adapter.weights_path.is_file():
            self.skipTest('TruFor checkpoint not downloaded locally.')

        base = _make_clean_card(seed=10)
        genuine_damaged_cases = {
            'undamaged': base,
            'creased': _add_fold_creases(base),
            'torn': _add_tear_corner(base),
            'blurred_compressed': _add_blur_and_compression(base),
        }
        tampered_cases = {
            'portrait_replaced': _add_portrait_replacement(base),
            'text_manipulated': _add_text_manipulation(base),
        }

        raw_fp_damaged = 0
        damaged_total = 0
        results_log = {}

        for name, img in genuine_damaged_cases.items():
            pred = adapter.predict(img, source_format='JPEG')
            # Raw score MUST remain completely separate from physical-damage payload
            self.assertIn('physical_damage', pred.raw_metadata)
            self.assertIn('model_reliability', pred.raw_metadata)
            self.assertIn('manual_review_recommendation', pred.raw_metadata)
            self.assertIn('score_calibration_notice', pred.raw_metadata)
            results_log[name] = {
                'score': pred.manipulation_score,
                'assessment': pred.assessment,
                'damage': pred.raw_metadata['physical_damage']['overall_damage_level'],
                'reliability': pred.raw_metadata['model_reliability']['level'],
                'rec': pred.raw_metadata['manual_review_recommendation']['code'],
                'limitations': len(pred.raw_metadata['physical_damage']['image_quality_limitations']),
            }
            if name != 'undamaged':
                damaged_total += 1
                if pred.assessment == 'POTENTIAL_ANOMALY':
                    raw_fp_damaged += 1

        for name, img in tampered_cases.items():
            pred = adapter.predict(img, source_format='JPEG')
            results_log[name] = {
                'score': pred.manipulation_score,
                'assessment': pred.assessment,
                'regions': len(pred.regions),
                'damage': pred.raw_metadata['physical_damage']['overall_damage_level'],
                'reliability': pred.raw_metadata['model_reliability']['level'],
                'rec': pred.raw_metadata['manual_review_recommendation']['code'],
            }

        print('\n=== MEASURED TRUFOR + PHYSICAL DAMAGE EVAL ===')
        for k, v in results_log.items():
            print(f'  {k}: {v}')
        print(f'  Raw TruFor FPR on synthetic genuine damaged docs: {raw_fp_damaged}/{damaged_total} ({raw_fp_damaged / max(1, damaged_total):.2f})')
        # Controlled digital portrait & text manipulations must produce localized AI region evidence
        # (raw uncalibrated score alone is NOT guaranteed >= 0.50 — proving why heatmaps & manual review matter)
        self.assertGreaterEqual(results_log['portrait_replaced']['regions'], 1)
        self.assertGreaterEqual(results_log['text_manipulated']['regions'], 1)


if __name__ == '__main__':
    unittest.main()
