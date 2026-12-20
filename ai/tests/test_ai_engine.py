"""Standalone unit tests for the independent VeriShield AI forensic engine (no Django required)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai.src import (  # noqa: E402
    BaseForensicModel,
    CheckpointIntegrityError,
    CheckpointMissingError,
    ForensicPrediction,
    InvalidInputError,
    ModelUnavailableError,
    UnsupportedFormatError,
    clear_model_cache,
    get_device_info,
    get_model,
    list_models,
    resolve_device,
)
from ai.src.adapters.catnet_adapter import CatNetAdapter  # noqa: E402
from ai.src.adapters.trufor_adapter import TruForAdapter  # noqa: E402
from ai.src.evaluation.metrics import compute_pixel_metrics  # noqa: E402
from ai.src.localization.regions import extract_anomaly_regions  # noqa: E402
from ai.src.preprocessing.image_loader import resize_for_inference, validate_rgb_array  # noqa: E402


class TestAIForensicEngine(unittest.TestCase):
    def setUp(self):
        clear_model_cache()

    def test_device_detection_and_resolution(self):
        info = get_device_info()
        self.assertIn('torch_installed', info)
        self.assertIn('cuda_available', info)
        self.assertEqual(resolve_device('cpu'), 'cpu')
        self.assertIn(resolve_device('auto'), {'cpu', 'cuda:0'})

    def test_registry_lists_trufor_and_blocked_catnet(self):
        models = list_models()
        names = {m['name'] for m in models}
        self.assertEqual(names, {'trufor', 'catnet'})
        catnet = next(m for m in models if m['name'] == 'catnet')
        self.assertFalse(catnet['enabled'])
        self.assertTrue(catnet['commercial_use_allowed'])
        self.assertIn('jpegio', catnet['blocker'])
        trufor = next(m for m in models if m['name'] == 'trufor')
        self.assertTrue(trufor['enabled'])
        self.assertFalse(trufor['commercial_use_allowed'])

    def test_catnet_adapter_reports_unavailable_honestly(self):
        adapter = CatNetAdapter()
        self.assertIsInstance(adapter, BaseForensicModel)
        dummy = np.zeros((64, 64, 3), dtype=np.uint8)
        with self.assertRaises(ModelUnavailableError):
            adapter.load_model()
        with self.assertRaises(ModelUnavailableError):
            adapter.predict(dummy, source_format='JPEG')

    def test_trufor_missing_checkpoint_and_bad_md5(self):
        with tempfile.TemporaryDirectory() as td:
            missing_path = Path(td) / 'does_not_exist.pth.tar'
            adapter = TruForAdapter(weights_path=missing_path, device='cpu')
            with self.assertRaises(CheckpointMissingError):
                adapter.load_model()

            fake_ckpt = Path(td) / 'bad.pth.tar'
            fake_ckpt.write_bytes(b'not-a-real-checkpoint')
            bad_adapter = TruForAdapter(
                weights_path=fake_ckpt,
                device='cpu',
                expected_md5='00000000000000000000000000000000',
            )
            with self.assertRaises(CheckpointIntegrityError):
                bad_adapter.load_model()

    def test_input_validation_and_unsupported_format(self):
        with self.assertRaises(InvalidInputError):
            validate_rgb_array(np.zeros((8, 8, 3), dtype=np.uint8))
        with self.assertRaises(InvalidInputError):
            validate_rgb_array(np.zeros((64, 64), dtype=np.uint8))
        with self.assertRaises(InvalidInputError):
            validate_rgb_array(np.zeros((64, 64, 3), dtype=np.float32))

        resized, scale = resize_for_inference(np.zeros((800, 1600, 3), dtype=np.uint8), max_dim=800)
        self.assertEqual(resized.shape[:2], (400, 800))
        self.assertAlmostEqual(scale, 0.5, places=3)

        adapter = TruForAdapter(device='cpu')
        with self.assertRaises(UnsupportedFormatError):
            adapter.predict(np.zeros((64, 64, 3), dtype=np.uint8), source_format='GIF')

    def test_mocked_localization_reliability_maps_and_metrics(self):
        adapter = TruForAdapter(device='cpu', region_prob_threshold=0.5, region_min_area_ratio=0.01)
        prob_map = np.zeros((100, 100), dtype=np.float32)
        prob_map[20:60, 30:70] = 0.88
        rel_map = np.full((100, 100), 0.92, dtype=np.float32)

        with patch.object(adapter, 'load_model', return_value=None), patch.object(
            adapter, '_run_forward', return_value=(prob_map, rel_map, 0.84)
        ):
            rgb = np.zeros((200, 200, 3), dtype=np.uint8)
            with patch.object(
                adapter,
                'preprocess',
                return_value={
                    'tensor': object(),
                    'original_size': (200, 200),
                    'inference_size': (100, 100),
                    'scale': 0.5,
                },
            ):
                pred = adapter.predict(rgb, source_format='JPEG', page=2)

        self.assertIsInstance(pred, ForensicPrediction)
        self.assertEqual(pred.assessment, 'POTENTIAL_ANOMALY')
        self.assertAlmostEqual(pred.manipulation_score, 0.84, places=4)
        self.assertEqual(len(pred.regions), 1)
        # Region coordinates must scale back to original 200x200 frame
        r = pred.regions[0]
        self.assertEqual(r['page'], 2)
        self.assertEqual(r['image_width'], 200)
        self.assertGreaterEqual(r['x1'], 55)
        self.assertLessEqual(r['x2'], 145)

        loc_img = adapter.generate_localization_map(pred)
        rel_img = adapter.generate_reliability_map(pred)
        self.assertEqual(loc_img.shape, (200, 200, 3))
        self.assertEqual(rel_img.shape, (200, 200, 3))

        gt = np.zeros((100, 100), dtype=np.uint8)
        gt[20:60, 30:70] = 1
        metrics = compute_pixel_metrics(prob_map, gt, threshold=0.5)
        self.assertEqual(metrics['iou'], 1.0)
        self.assertEqual(metrics['f1'], 1.0)

        regions = extract_anomaly_regions(prob_map, reliability_map=rel_map, original_size=(100, 100))
        self.assertEqual(len(regions), 1)
        self.assertAlmostEqual(regions[0]['mean_reliability'], 0.92, places=2)

    def test_unknown_model_and_singleton_cache(self):
        with self.assertRaises(ModelUnavailableError):
            get_model('nonexistent_model')
        a1 = get_model('trufor')
        a2 = get_model('trufor')
        self.assertIs(a1, a2)

    def test_trufor_loads_with_colliding_host_config_and_models_modules(self):
        import types

        fake_config = types.ModuleType('config')
        fake_models = types.ModuleType('models')
        adapter = TruForAdapter(device='cpu')
        if not adapter.weights_path.is_file():
            self.skipTest('TruFor checkpoint not downloaded locally.')

        had_config = 'config' in sys.modules
        orig_config = sys.modules.get('config')
        had_models = 'models' in sys.modules
        orig_models = sys.modules.get('models')
        sys.modules['config'] = fake_config
        sys.modules['models'] = fake_models
        try:
            pred = adapter.predict(np.full((64, 64, 3), 210, dtype=np.uint8), source_format='JPEG')
            self.assertIs(sys.modules['config'], fake_config)
            self.assertIs(sys.modules['models'], fake_models)
            self.assertIsNotNone(adapter._model)
            self.assertIsNotNone(pred.manipulation_score)
            self.assertEqual(pred.localization_prob_map.shape, (64, 64))
        finally:
            if had_config:
                sys.modules['config'] = orig_config
            else:
                sys.modules.pop('config', None)
            if had_models:
                sys.modules['models'] = orig_models
            else:
                sys.modules.pop('models', None)


if __name__ == '__main__':
    unittest.main()
