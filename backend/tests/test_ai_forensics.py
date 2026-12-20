"""Backend API & persistence integration tests for the independent AI forensic engine."""

import io
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pymupdf
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from ai.src import CheckpointMissingError, ForensicPrediction, ModelMetadata
from apps.audit.models import AuditEventType, AuditLog
from apps.documents.models import DocumentType
from apps.forensics.models import AIForensicAnalysis, AIForensicStatus

User = get_user_model()


def _make_jpeg_bytes(w: int = 320, h: int = 240) -> bytes:
    arr = np.full((h, w, 3), 210, dtype=np.uint8)
    arr[60:140, 90:200] = (40, 90, 180)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format='JPEG', quality=85)
    return buf.getvalue()


def _make_two_page_pdf() -> bytes:
    doc = pymupdf.open()
    for label in ('AI TEST PAGE 1', 'AI TEST PAGE 2'):
        p = doc.new_page(width=500, height=360)
        p.insert_text((40, 60), label, fontsize=16)
    raw = doc.tobytes()
    doc.close()
    return raw


class AIForensicsIntegrationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()

        self.user_a = User.objects.create_user(
            email='ai.officer.a@verishield.gov',
            full_name='AI Officer A',
            password='StrongPassword!2026',
        )
        self.user_b = User.objects.create_user(
            email='ai.officer.b@verishield.gov',
            full_name='AI Officer B',
            password='StrongPassword!2026',
        )
        self.client.force_authenticate(user=self.user_a)

    def tearDown(self):
        self.override.disable()
        self.temp_dir.cleanup()

    def _upload(self, name: str, raw: bytes, content_type: str) -> str:
        res = self.client.post(
            '/api/documents/upload/',
            {'document': SimpleUploadedFile(name, raw, content_type=content_type), 'document_type': DocumentType.OTHER},
            format='multipart',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        return res.data['data']['document']['id']

    def _fake_adapter(self):
        adapter = MagicMock()
        adapter.get_model_metadata.return_value = ModelMetadata(
            name='trufor',
            display_name='TruFor (Mocked Unit Test)',
            version='1.0-cvpr2023',
            license='Non-commercial',
            commercial_use_allowed=False,
            supported_formats=['JPEG', 'PNG', 'PDF_RENDERED_PAGE'],
            checkpoint_path='/fake/trufor.pth.tar',
            checkpoint_available=True,
            device='cpu',
        )

        def fake_predict(rgb, source_format='JPEG', page=1):
            h, w = rgb.shape[:2]
            prob = np.zeros((h, w), dtype=np.float32)
            prob[20:80, 30:100] = 0.85
            rel = np.full((h, w), 0.9, dtype=np.float32)
            return ForensicPrediction(
                model_name='trufor',
                model_version='1.0-cvpr2023',
                checkpoint_identifier='trufor.pth.tar:md5:test00000000',
                device='cpu',
                inference_time_ms=123,
                input_width=w,
                input_height=h,
                original_width=w,
                original_height=h,
                manipulation_score=0.77,
                localization_prob_map=prob,
                reliability_prob_map=rel,
                regions=[{'page': page, 'x1': 30, 'y1': 20, 'x2': 100, 'y2': 80, 'nx1': 0.1, 'ny1': 0.1, 'nx2': 0.4, 'ny2': 0.4}],
                status='COMPLETED',
                assessment='POTENTIAL_ANOMALY',
                raw_metadata={'source_format': source_format, 'page_num': page},
            )

        adapter.predict.side_effect = fake_predict
        adapter.generate_localization_map.side_effect = lambda pred: np.zeros((pred.original_height, pred.original_width, 3), dtype=np.uint8)
        adapter.generate_reliability_map.side_effect = lambda pred: np.full((pred.original_height, pred.original_width, 3), 120, dtype=np.uint8)
        return adapter

    def test_ai_analyze_persist_evidence_pdf_page_and_security(self):
        pdf_id = self._upload('sample_ai.pdf', _make_two_page_pdf(), 'application/pdf')
        fake_adapter = self._fake_adapter()

        with patch('ai.src.get_model', return_value=fake_adapter):
            res = self.client.post(f'/api/forensics/documents/{pdf_id}/ai-analyze/', {'page': 2, 'model': 'trufor'}, format='json')

        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        analysis = res.data['data']['analysis']
        aid = analysis['id']
        self.assertEqual(analysis['page_num'], 2)
        self.assertEqual(analysis['input_source_type'], 'pdf_rendered_page')
        self.assertEqual(analysis['status'], AIForensicStatus.COMPLETED)
        self.assertEqual(analysis['assessment'], 'POTENTIAL_ANOMALY')
        self.assertAlmostEqual(analysis['manipulation_score'], 0.77, places=4)
        self.assertIn('localization', analysis['evidence_urls'])
        self.assertIn('reliability', analysis['evidence_urls'])
        self.assertEqual(AIForensicAnalysis.objects.filter(document_id=pdf_id).count(), 1)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.AI_FORENSIC_COMPLETED, entity_id=aid).exists())

        # Strict per-page lookup: page 1 has no AI analysis; page 2 returns aid
        p1 = self.client.get(f'/api/forensics/documents/{pdf_id}/ai-results/?page=1&model=trufor')
        p2 = self.client.get(f'/api/forensics/documents/{pdf_id}/ai-results/?page=2&model=trufor')
        self.assertEqual(p1.status_code, status.HTTP_200_OK)
        self.assertIsNone(p1.data['data']['analysis'])
        self.assertEqual(p2.data['data']['analysis']['id'], aid)
        self.assertEqual(p2.data['data']['analyzed_pages'], [2])

        # Detail + private evidence streaming
        self.assertEqual(self.client.get(f'/api/forensics/ai-analyses/{aid}/').status_code, status.HTTP_200_OK)
        for kind in ('localization', 'reliability'):
            ev = self.client.get(f'/api/forensics/ai-analyses/{aid}/evidence/?kind={kind}')
            self.assertEqual(ev.status_code, status.HTTP_200_OK)
            self.assertEqual(ev['Content-Type'], 'image/png')
            self.assertEqual(ev['X-Content-Type-Options'], 'nosniff')
            self.assertIn('no-store', ev['Cache-Control'])
            for closer in list(getattr(ev, '_resource_closers', [])):
                closer()

        # Invalid evidence kind -> 404
        self.assertEqual(
            self.client.get(f'/api/forensics/ai-analyses/{aid}/evidence/?kind=unknown').status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Ownership & auth enforcement
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.post(f'/api/forensics/documents/{pdf_id}/ai-analyze/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/forensics/documents/{pdf_id}/ai-results/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/forensics/ai-analyses/{aid}/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.get(f'/api/forensics/ai-analyses/{aid}/evidence/?kind=localization').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(f'/api/forensics/ai-analyses/{aid}/evidence/?kind=localization').status_code, status.HTTP_401_UNAUTHORIZED)

    def test_missing_checkpoint_and_catnet_return_503_model_unavailable(self):
        doc_id = self._upload('sample.jpg', _make_jpeg_bytes(), 'image/jpeg')

        missing_adapter = MagicMock()
        missing_adapter.get_model_metadata.return_value = ModelMetadata(
            name='trufor',
            display_name='TruFor',
            version='1.0-cvpr2023',
            license='Non-commercial',
            commercial_use_allowed=False,
            supported_formats=['JPEG'],
            checkpoint_path='/missing.pth.tar',
            checkpoint_available=False,
            device='cpu',
        )
        missing_adapter.predict.side_effect = CheckpointMissingError('TruFor checkpoint missing.')

        with patch('ai.src.get_model', return_value=missing_adapter):
            res = self.client.post(f'/api/forensics/documents/{doc_id}/ai-analyze/', {'model': 'trufor'}, format='json')
        self.assertEqual(res.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(res.data['errors']['analysis']['status'], AIForensicStatus.MODEL_UNAVAILABLE)

        # Real CAT-Net adapter must honestly return 503 MODEL_UNAVAILABLE
        cat_res = self.client.post(f'/api/forensics/documents/{doc_id}/ai-analyze/', {'model': 'catnet'}, format='json')
        self.assertEqual(cat_res.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(cat_res.data['errors']['analysis']['status'], AIForensicStatus.MODEL_UNAVAILABLE)

    def test_run_all_and_explicit_pages_batch_analysis(self):
        pdf_id = self._upload('two_page_batch.pdf', _make_two_page_pdf(), 'application/pdf')
        fake = self._fake_adapter()

        with patch('ai.src.get_model', return_value=fake):
            # 1) run_all=True processes both pages 1 and 2 in a single batch call
            res = self.client.post(
                f'/api/forensics/documents/{pdf_id}/ai-analyze/',
                {'model': 'trufor', 'run_all': True, 'page': 1},
                format='json',
            )
            self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
            data = res.data['data']
            self.assertEqual(data['page_count'], 2)
            self.assertEqual(data['analyzed_pages'], [1, 2])
            self.assertEqual(data['failed_pages'], [])
            self.assertEqual(len(data['analyses']), 2)
            self.assertEqual({a['page_num'] for a in data['analyses']}, {1, 2})
            self.assertEqual(data['analysis']['page_num'], 1)
            self.assertEqual(
                AIForensicAnalysis.objects.filter(document_id=pdf_id, status=AIForensicStatus.COMPLETED).count(),
                2,
            )

            # 2) Explicit pages=[1, 2] increments versions cleanly on both pages
            res_exp = self.client.post(
                f'/api/forensics/documents/{pdf_id}/ai-analyze/',
                {'model': 'trufor', 'pages': [1, 2], 'page': 2},
                format='json',
            )
            self.assertEqual(res_exp.status_code, status.HTTP_201_CREATED, res_exp.data)
            self.assertEqual(res_exp.data['data']['analyzed_pages'], [1, 2])
            self.assertEqual(res_exp.data['data']['analysis']['page_num'], 2)
            self.assertEqual(
                AIForensicAnalysis.objects.filter(document_id=pdf_id, status=AIForensicStatus.COMPLETED).count(),
                4,
            )

        # 3) Out-of-range page in pages list rejected with 400
        bad = self.client.post(
            f'/api/forensics/documents/{pdf_id}/ai-analyze/',
            {'model': 'trufor', 'pages': [1, 99]},
            format='json',
        )
        self.assertEqual(bad.status_code, status.HTTP_400_BAD_REQUEST)

        # 4) Persisted results endpoint lists both analyzed pages
        get_res = self.client.get(f'/api/forensics/documents/{pdf_id}/ai-results/?model=trufor')
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)
        self.assertEqual(get_res.data['data']['analyzed_pages'], [1, 2])
