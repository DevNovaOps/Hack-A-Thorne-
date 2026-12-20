"""Comprehensive backend API, security, consent, privacy, and retention tests for Face Verification."""

import io
import tempfile
from datetime import timedelta
from unittest.mock import MagicMock, patch

import numpy as np
import pymupdf
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from ai.face_verification.exceptions import MultipleFacesError
from apps.audit.models import AuditEventType, AuditLog
from apps.documents.models import DocumentType
from apps.face_verification.models import FaceVerification, FaceVerificationStatus, LivenessStatus
from apps.face_verification.services import purge_expired_selfies

User = get_user_model()


def _make_img_bytes(fmt: str = 'JPEG', w: int = 320, h: int = 280) -> bytes:
    arr = np.full((h, w, 3), 215, dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format=fmt)
    return buf.getvalue()


def _make_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=500, height=360)
    page.insert_text((40, 60), 'SYNTHETIC ID DOCUMENT FOR FACE TEST', fontsize=14)
    raw = doc.tobytes()
    doc.close()
    return raw


class FaceVerificationAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()

        self.user_a = User.objects.create_user(
            email='face.a@verishield.gov',
            full_name='Face Officer A',
            password='StrongPassword!2026',
        )
        self.user_b = User.objects.create_user(
            email='face.b@verishield.gov',
            full_name='Face Officer B',
            password='StrongPassword!2026',
        )
        self.client.force_authenticate(user=self.user_a)

        doc_res = self.client.post(
            '/api/documents/upload/',
            {'document': SimpleUploadedFile('id_card.pdf', _make_pdf_bytes(), content_type='application/pdf'), 'document_type': DocumentType.PASSPORT},
            format='multipart',
        )
        self.assertEqual(doc_res.status_code, status.HTTP_201_CREATED, doc_res.data)
        self.document_id = doc_res.data['data']['document']['id']

        scr_res = self.client.post(
            '/api/screenings/',
            {'document_id': self.document_id, 'screening_type': 'Identity & Document Screening'},
            format='json',
        )
        self.assertEqual(scr_res.status_code, status.HTTP_201_CREATED, scr_res.data)
        self.screening_id = scr_res.data['data']['screening']['id']

    def tearDown(self):
        self.override.disable()
        self.temp_dir.cleanup()

    def test_requires_explicit_consent_and_rejects_invalid_or_oversized_uploads(self):
        selfie = SimpleUploadedFile('selfie.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
        no_consent = self.client.post(
            f'/api/face-verification/screenings/{self.screening_id}/verify/',
            {'selfie': selfie, 'consent_given': 'false', 'capture_source': 'upload'},
            format='multipart',
        )
        self.assertEqual(no_consent.status_code, status.HTTP_400_BAD_REQUEST)

        bad_file = SimpleUploadedFile('fake.jpg', b'not-a-real-image', content_type='image/jpeg')
        bad_res = self.client.post(
            f'/api/face-verification/screenings/{self.screening_id}/verify/',
            {'selfie': bad_file, 'consent_given': 'true', 'capture_source': 'upload'},
            format='multipart',
        )
        self.assertEqual(bad_res.status_code, status.HTTP_400_BAD_REQUEST)

        with override_settings(MAX_SELFIE_UPLOAD_SIZE=100):
            # Re-read module setting via patching MAX_SELFIE_BYTES
            with patch('apps.face_verification.services.MAX_SELFIE_BYTES', 100):
                big = SimpleUploadedFile('big.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
                big_res = self.client.post(
                    f'/api/face-verification/screenings/{self.screening_id}/verify/',
                    {'selfie': big, 'consent_given': 'true', 'capture_source': 'upload'},
                    format='multipart',
                )
                self.assertEqual(big_res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_full_api_persistence_privacy_review_retention_and_security(self):
        fake_pipe = MagicMock()
        fake_pipe.get_status.return_value = {'detector': {'available': True}, 'embedder': {'available': True}, 'liveness': {'available': True}}
        fake_pipe.verify_bytes.return_value = {
            'verification_status': FaceVerificationStatus.INCONCLUSIVE,
            'model_name': 'face_recognition_sface_2021dec',
            'model_version': '2021dec',
            'detector_model': 'face_detection_yunet_2023mar',
            'similarity_metric': 'cosine',
            'similarity_score': 0.62341,
            'threshold_version': 'sface-cosine-exp-0.1-uncalibrated',
            'threshold_calibrated': False,
            'document_face': {'detected': True, 'face_count': 1, 'normalized_bbox': {'nx1': 0.1, 'ny1': 0.2, 'nx2': 0.3, 'ny2': 0.5}},
            'selfie_face': {'detected': True, 'face_count': 1, 'normalized_bbox': {'nx1': 0.2, 'ny1': 0.2, 'nx2': 0.6, 'ny2': 0.7}},
            'document_quality': {'usable': True, 'overall_status': 'GOOD', 'issues': [], 'metrics': {}},
            'selfie_quality': {'usable': True, 'overall_status': 'GOOD', 'issues': [], 'metrics': {}},
            'liveness': {'status': LivenessStatus.LIVENESS_NOT_VERIFIED, 'explanation': 'Static upload cannot prove liveness.'},
            'manual_review_required': True,
            'explanation': 'Uncalibrated threshold — manual review required.',
            'probability_disclaimer': 'Cosine similarity is NOT a percentage probability of identity.',
            'stages': [{'stage': 'similarity_comparison', 'status': 'INCONCLUSIVE'}],
            'processing_time_ms': 42,
        }

        with patch('ai.face_verification.get_face_pipeline', return_value=fake_pipe):
            selfie = SimpleUploadedFile('selfie.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
            res = self.client.post(
                f'/api/face-verification/screenings/{self.screening_id}/verify/',
                {'selfie': selfie, 'consent_given': 'true', 'capture_source': 'upload', 'page': '1'},
                format='multipart',
            )

        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        ver = res.data['data']['verification']
        vid = ver['id']
        self.assertEqual(ver['verification_status'], FaceVerificationStatus.INCONCLUSIVE)
        self.assertEqual(ver['liveness_status'], LivenessStatus.LIVENESS_NOT_VERIFIED)
        self.assertAlmostEqual(ver['similarity_score'], 0.62341, places=5)
        self.assertTrue(ver['consent_given'])
        self.assertNotIn('selfie_storage_path', ver)
        self.assertNotIn('embedding', ver)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.FACE_VERIFICATION_COMPLETED, entity_id=vid).exists())

        # Ensure ZERO biometric images/embeddings in audit metadata
        audit_entry = AuditLog.objects.get(event_type=AuditEventType.FACE_VERIFICATION_COMPLETED, entity_id=vid)
        self.assertNotIn('embedding', str(audit_entry.metadata).lower())
        self.assertNotIn('selfie.jpg', str(audit_entry.metadata).lower())

        # Private selfie streaming headers
        sf_res = self.client.get(f'/api/face-verification/{vid}/selfie/')
        self.assertEqual(sf_res.status_code, status.HTTP_200_OK)
        self.assertEqual(sf_res['X-Content-Type-Options'], 'nosniff')
        self.assertIn('no-store', sf_res['Cache-Control'])
        for closer in list(getattr(sf_res, '_resource_closers', [])):
            closer()

        # Officer review recording: test all 3 decisions (APPROVED, ESCALATED, REJECTED),
        # confirm officer identity/timestamp persist, and original INCONCLUSIVE model output NEVER mutates to MATCH
        for dec in ('APPROVED', 'ESCALATED', 'REJECTED'):
            rev_res = self.client.post(
                f'/api/face-verification/{vid}/review/',
                {'decision': dec, 'notes': f'Officer decision: {dec}.'},
                format='json',
            )
            self.assertEqual(rev_res.status_code, status.HTTP_200_OK)
            rver = rev_res.data['data']['verification']
            self.assertEqual(rver['officer_review_decision'], dec)
            self.assertEqual(rver['officer_review_notes'], f'Officer decision: {dec}.')
            self.assertEqual(rver['reviewed_by_id'], str(self.user_a.id))
            self.assertEqual(rver['reviewed_by_email'], self.user_a.email)
            self.assertEqual(rver['reviewed_by_name'], self.user_a.full_name)
            self.assertIsNotNone(rver['reviewed_at'])
            # Original model output MUST stay preserved & never auto-promote INCONCLUSIVE to MATCH
            self.assertEqual(rver['verification_status'], FaceVerificationStatus.INCONCLUSIVE)
            self.assertAlmostEqual(rver['similarity_score'], 0.62341, places=5)
        self.assertEqual(AuditLog.objects.filter(event_type=AuditEventType.FACE_VERIFICATION_REVIEWED, entity_id=vid).count(), 3)

        # Screening results & detail endpoints
        with patch('ai.face_verification.get_face_pipeline', return_value=fake_pipe):
            list_res = self.client.get(f'/api/face-verification/screenings/{self.screening_id}/results/')
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertEqual(list_res.data['data']['verification']['id'], vid)
        self.assertEqual(self.client.get(f'/api/face-verification/{vid}/').status_code, status.HTTP_200_OK)

        # Ownership & auth enforcement
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.get(f'/api/face-verification/{vid}/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/face-verification/{vid}/selfie/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/face-verification/screenings/{self.screening_id}/results/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post(f'/api/face-verification/{vid}/review/', {'decision': 'APPROVED'}, format='json').status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(f'/api/face-verification/{vid}/selfie/').status_code, status.HTTP_401_UNAUTHORIZED)

        # Retention cleanup removes aged selfie artifacts
        FaceVerification.objects.filter(pk=vid).update(created_at=timezone.now() - timedelta(hours=30))
        purged = purge_expired_selfies(retention_hours=24)
        self.assertEqual(purged, 1)
        self.client.force_authenticate(user=self.user_a)
        self.assertEqual(self.client.get(f'/api/face-verification/{vid}/selfie/').status_code, status.HTTP_404_NOT_FOUND)

    def test_multiple_faces_in_selfie_returns_422_processing_failed(self):
        fake_pipe = MagicMock()
        fake_pipe.verify_bytes.side_effect = MultipleFacesError('Detected 2 faces in selfie.')
        with patch('ai.face_verification.get_face_pipeline', return_value=fake_pipe):
            selfie = SimpleUploadedFile('multi.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
            res = self.client.post(
                f'/api/face-verification/screenings/{self.screening_id}/verify/',
                {'selfie': selfie, 'consent_given': 'true', 'capture_source': 'upload'},
                format='multipart',
            )
        self.assertEqual(res.status_code, status.HTTP_422_UNPROCESSABLE_ENTITY)
        self.assertEqual(res.data['errors']['verification']['verification_status'], FaceVerificationStatus.PROCESSING_FAILED)

    def test_real_missing_face_pdf_end_to_end_without_mocks(self):
        selfie = SimpleUploadedFile('blank.png', _make_img_bytes('PNG'), content_type='image/png')
        res = self.client.post(
            f'/api/face-verification/screenings/{self.screening_id}/verify/',
            {'selfie': selfie, 'consent_given': 'true', 'capture_source': 'upload'},
            format='multipart',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        ver = res.data['data']['verification']
        self.assertEqual(ver['verification_status'], FaceVerificationStatus.INCONCLUSIVE)
        self.assertIsNone(ver['similarity_score'])
        self.assertEqual(ver['liveness_status'], LivenessStatus.LIVENESS_NOT_VERIFIED)
