"""Comprehensive region-aware physical-damage, reliability-limitation & TruFor eval tests."""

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
    classify_box_region_type,
    summarize_reliability_and_recommendation,
)


def _make_clean_card(w: int = 768, h: int = 512, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    base = np.full((h, w, 3), (228, 233, 239), dtype=np.uint8)
    noise = rng.integers(-4, 5, size=(h, w, 3), dtype=np.int16)
    base = np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    # Primary portrait area
    for y in range(130, 340):
        for x in range(55, 225):
            base[y, x] = (
                int(165 + (y - 130) * 0.15),
                int(138 + (x - 55) * 0.12),
                int(118 + ((x + y) % 10)),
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


def _add_secondary_portrait(rgb: np.ndarray) -> np.ndarray:
    out = rgb.copy()
    # Blue-tinted secondary/ghost portrait on opposite side
    cv2.ellipse(out, (635, 230), (65, 88), 0, 0, 360, (120, 165, 220), -1)
    cv2.circle(out, (635, 200), 28, (90, 130, 195), -1)
    return out


def _add_red_stamp(rgb: np.ndarray) -> np.ndarray:
    out = rgb.copy()
    cv2.circle(out, (540, 260), 68, (215, 38, 38), 6)
    cv2.putText(out, 'STAMP', (492, 268), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (215, 38, 38), 3)
    return out


def _add_security_pattern(rgb: np.ndarray) -> np.ndarray:
    out = rgb.astype(np.float32).copy()
    h, w = out.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    wave = (np.sin(xx * 0.45) * np.cos(yy * 0.45) + np.sin((xx + yy) * 0.25)) * 11.0
    out[..., 1] += wave * 0.7
    out[..., 2] += wave
    return np.clip(out, 0, 255).astype(np.uint8)


def _add_diffuse_stain(rgb: np.ndarray) -> np.ndarray:
    out = rgb.astype(np.float32).copy()
    h, w = out.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    # Broad soft coffee-like brown discoloration blotch away from portrait/text
    dist = np.sqrt(((xx - 520.0) / 95.0) ** 2 + ((yy - 360.0) / 70.0) ** 2)
    mask = np.clip(1.0 - dist, 0.0, 1.0) ** 1.4
    out[..., 0] -= mask * 18.0
    out[..., 1] -= mask * 55.0
    out[..., 2] -= mask * 95.0
    return np.clip(out, 0, 255).astype(np.uint8)


def _add_fold_creases(rgb: np.ndarray) -> np.ndarray:
    out = rgb.astype(np.float32).copy()
    h, w = out.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    d1 = np.abs((yy - h * 0.15) - 0.65 * (xx - w * 0.1))
    d2 = np.abs((yy - h * 0.85) + 0.55 * (xx - w * 0.1))
    out -= np.exp(-(d1 ** 2) / 10.0)[..., None] * 48.0
    out += np.exp(-((d1 - 4.0) ** 2) / 8.0)[..., None] * 28.0
    out -= np.exp(-(d2 ** 2) / 10.0)[..., None] * 42.0
    return np.clip(out, 0, 255).astype(np.uint8)


def _add_tear_corner(rgb: np.ndarray) -> np.ndarray:
    h, w = rgb.shape[:2]
    canvas = np.full((h + 40, w + 40, 3), 255, dtype=np.uint8)
    canvas[20:20 + h, 20:20 + w] = rgb
    pts = np.array([[w - 110, 20], [w + 20, 20], [w + 20, 175], [w - 15, 130], [w - 50, 95], [w - 85, 60]], dtype=np.int32)
    cv2.fillPoly(canvas, [pts], (255, 255, 255))
    return canvas


def _add_overexposure(rgb: np.ndarray) -> np.ndarray:
    out = rgb.astype(np.float32).copy()
    h, w = out.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    glare = np.exp(-(((xx - w * 0.45) ** 2) + ((yy - h * 0.45) ** 2)) / (2.0 * (220.0 ** 2)))
    out += glare[..., None] * 140.0
    return np.clip(out, 0, 255).astype(np.uint8)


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
    out[130:340, 55:225] = rng.integers(25, 235, size=(210, 170, 3), dtype=np.uint8)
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
    draw.rectangle((255, 224, 480, 256), fill=(252, 252, 252))
    draw.text((260, 230), 'DOB: 09/09/1999', fill=(10, 10, 10))
    buf2 = io.BytesIO()
    img.save(buf2, format='JPEG', quality=98)
    buf2.seek(0)
    return np.asarray(Image.open(buf2).convert('RGB'), dtype=np.uint8)


class TestRegionAwarePhysicalDamage(unittest.TestCase):
    def test_genuine_passport_with_portrait_and_secondary_portrait(self):
        img = _add_secondary_portrait(_make_clean_card())
        ctx = {
            'portrait_regions': [{'x1': 55, 'y1': 130, 'x2': 225, 'y2': 340, 'image_width': 768, 'image_height': 512}],
            'secondary_portrait_regions': [{'x1': 565, 'y1': 140, 'x2': 705, 'y2': 320, 'image_width': 768, 'image_height': 512}],
            'mrz_regions': [{'x1': 40, 'y1': 420, 'x2': 720, 'y2': 470, 'image_width': 768, 'image_height': 512}],
            'text_regions': [{'x1': 260, 'y1': 135, 'x2': 500, 'y2': 160, 'image_width': 768, 'image_height': 512}],
        }
        res = assess_physical_damage_and_quality(img, region_context=ctx)
        rtypes = {ra['region_type'] for ra in res['region_assessments']}
        self.assertIn('PORTRAIT', rtypes)
        self.assertIn('SECONDARY_PORTRAIT', rtypes)
        self.assertIn('MRZ', rtypes)
        self.assertIn('TEXT', rtypes)
        # Neither portrait nor secondary portrait should be reported as a stain!
        self.assertFalse(res['details']['stains_and_discoloration']['detected'], res['details']['stains_and_discoloration'])

    def test_passport_with_stamp_and_colored_ink_not_mislabeled_as_stain(self):
        img = _add_red_stamp(_make_clean_card())
        ctx = {
            'portrait_regions': [{'x1': 55, 'y1': 130, 'x2': 225, 'y2': 340, 'image_width': 768, 'image_height': 512}],
            'stamp_regions': [{'x1': 465, 'y1': 185, 'x2': 615, 'y2': 335, 'image_width': 768, 'image_height': 512}],
        }
        res = assess_physical_damage_and_quality(img, region_context=ctx)
        rtypes = {ra['region_type'] for ra in res['region_assessments']}
        self.assertIn('STAMP_OR_INK', rtypes)
        self.assertFalse(res['details']['stains_and_discoloration']['detected'], res['details']['stains_and_discoloration'])

    def test_genuine_security_background_pattern_detected_and_excluded_from_stains(self):
        img = _add_security_pattern(_make_clean_card())
        res = assess_physical_damage_and_quality(img)
        self.assertTrue(res['security_pattern']['detected'], res['security_pattern'])
        rtypes = {ra['region_type'] for ra in res['region_assessments']}
        self.assertIn('SECURITY_PATTERN', rtypes)
        self.assertFalse(res['details']['stains_and_discoloration']['detected'])

    def test_stained_document_detected_as_paper_discoloration(self):
        img = _add_diffuse_stain(_make_clean_card())
        ctx = {'portrait_regions': [{'x1': 55, 'y1': 130, 'x2': 225, 'y2': 340, 'image_width': 768, 'image_height': 512}]}
        res = assess_physical_damage_and_quality(img, region_context=ctx)
        self.assertTrue(res['details']['stains_and_discoloration']['detected'], res['details']['stains_and_discoloration'])
        self.assertTrue(any(ra['region_type'] == 'PAPER_BACKGROUND' and ra['manual_inspection_required'] for ra in res['region_assessments']))

    def test_creased_torn_overexposed_and_blurred_documents(self):
        creased = assess_physical_damage_and_quality(_add_fold_creases(_make_clean_card()))
        self.assertTrue(creased['details']['creases_and_folds']['detected'])

        torn = assess_physical_damage_and_quality(_add_tear_corner(_make_clean_card()))
        self.assertTrue(torn['details']['tears_and_missing_regions']['detected'])

        overexp = assess_physical_damage_and_quality(_add_overexposure(_make_clean_card()))
        self.assertTrue(overexp['details']['perspective_and_illumination']['overexposed'], overexp['details']['perspective_and_illumination'])
        rel_over = summarize_reliability_and_recommendation(
            manipulation_score=0.55,
            reliability_map=np.full((64, 64), 0.70, dtype=np.float32),
            regions=[],
            physical_damage=overexp,
            image_size=(768, 512),
        )
        reasons = {l['reason'] for l in rel_over['reliability_limitations']}
        self.assertIn('OVEREXPOSURE', reasons)
        self.assertEqual(len(rel_over['interpretation_notice']), 5)

        blur = assess_physical_damage_and_quality(_add_blur_and_compression(_make_clean_card()))
        self.assertEqual(blur['details']['blur_and_quality']['blur_level'], 'BLURRY')

    def test_unknown_region_fallback(self):
        rtype = classify_box_region_type((320, 220, 380, 280), {}, 768, 512, security_pattern_present=False)
        self.assertEqual(rtype, 'UNKNOWN')

    def test_varied_labeled_set_trufor_false_positive_measurement(self):
        adapter = TruForAdapter(device='cpu')
        if not adapter.weights_path.is_file():
            self.skipTest('TruFor checkpoint not downloaded locally.')

        base = _make_clean_card(seed=10)
        ctx = {
            'portrait_regions': [{'x1': 55, 'y1': 130, 'x2': 225, 'y2': 340, 'image_width': 768, 'image_height': 512}],
            'stamp_regions': [{'x1': 465, 'y1': 185, 'x2': 615, 'y2': 335, 'image_width': 768, 'image_height': 512}],
        }
        non_tampered = {
            'clean_portrait_ghost': (_add_secondary_portrait(base), ctx),
            'stamped_passport': (_add_red_stamp(base), ctx),
            'security_pattern': (_add_security_pattern(base), None),
            'stained': (_add_diffuse_stain(base), ctx),
            'creased': (_add_fold_creases(base), ctx),
            'torn': (_add_tear_corner(base), None),
            'overexposed': (_add_overexposure(base), ctx),
            'blurred_compressed': (_add_blur_and_compression(base), ctx),
        }
        tampered = {
            'portrait_replaced': (_add_portrait_replacement(base), ctx),
            'text_manipulated': (_add_text_manipulation(base), ctx),
        }

        fp_count = 0
        print('\n=== VARIED SYNTHETIC TRUFOR + REGION-AWARE EVAL (NOT PRODUCTION ACCURACY) ===')
        for label, (img, rctx) in non_tampered.items():
            pred = adapter.predict(img, source_format='JPEG', region_context=rctx)
            self.assertIn('interpretation_notice', pred.raw_metadata)
            self.assertIn('reliability_limitations', pred.raw_metadata)
            self.assertIn('region_assessments', pred.raw_metadata['physical_damage'])
            if pred.assessment == 'POTENTIAL_ANOMALY':
                fp_count += 1
            print(
                f'  [GENUINE]  {label:20s} score={pred.manipulation_score:.4f} '
                f'assess={pred.assessment:19s} dmg={pred.raw_metadata["physical_damage"]["overall_damage_level"]:11s} '
                f'limits={[x["reason"] for x in pred.raw_metadata["reliability_limitations"]]}'
            )

        for label, (img, rctx) in tampered.items():
            pred = adapter.predict(img, source_format='JPEG', region_context=rctx)
            reg_types = [r.get('region_type') for r in pred.regions]
            print(
                f'  [TAMPERED] {label:20s} score={pred.manipulation_score:.4f} '
                f'assess={pred.assessment:19s} regions={len(pred.regions)} types={reg_types}'
            )
        print(f'  Synthetic raw TruFor FP (score>=0.50): {fp_count}/{len(non_tampered)} ({fp_count / len(non_tampered):.2f})')


if __name__ == '__main__':
    unittest.main()
