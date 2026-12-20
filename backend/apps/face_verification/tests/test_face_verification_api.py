"""Comprehensive backend API, security, consent, privacy, and retention tests for Face Verification."""

import io
import sys
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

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

from ai.face_verification.exceptions import FaceModelUnavailableError, MultipleFacesError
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
        self.assertEqual(ver['assessment_status'], 'INSUFFICIENT EVIDENCE')
        self.assertIsNone(ver['similarity_score'])
        self.assertEqual(ver['liveness_status'], LivenessStatus.LIVENESS_NOT_VERIFIED)
        self.assertEqual(ver['liveness_display_status'], 'NOT VERIFIED — STATIC IMAGE')
        self.assertEqual(
            ver['liveness_display_explanation'],
            'Liveness not verified — a static image cannot establish physical presence.',
        )
        self.assertEqual(len(ver['pipeline_stages']), 9)
        smap = {s['key']: s['status'] for s in ver['pipeline_stages']}
        self.assertEqual(smap['face_alignment'], 'SKIPPED')
        self.assertEqual(smap['embedding_generation'], 'SKIPPED')
        self.assertEqual(
            ver['pipeline_summary'],
            {
                'total_technical': 8,
                'assessed': 1,
                'passed': 0,
                'warnings': 0,
                'unverified': 1,
                'not_completed': 7,
            },
        )

    def _run_mocked_verify(self, *, sim, calibrated, ver_status, liveness_status, capture_source='upload', doc_usable=True, selfie_usable=True, ad_hoc_liveness=None):
        fake_pipe = MagicMock()
        fake_pipe.verify_bytes.return_value = {
            'verification_status': ver_status,
            'model_name': 'face_recognition_sface_2021dec',
            'model_version': '2021dec',
            'detector_model': 'face_detection_yunet_2023mar',
            'similarity_metric': 'cosine',
            'similarity_score': sim,
            'threshold_version': 'sface-cosine-calibrated-1.0' if calibrated else 'sface-cosine-exp-0.1-uncalibrated',
            'threshold_calibrated': calibrated,
            'document_face': {'detected': True, 'face_count': 1, 'normalized_bbox': {'nx1': 0.1, 'ny1': 0.1, 'nx2': 0.3, 'ny2': 0.4}},
            'selfie_face': {'detected': True, 'face_count': 1, 'normalized_bbox': {'nx1': 0.2, 'ny1': 0.2, 'nx2': 0.5, 'ny2': 0.6}},
            'document_quality': {'usable': doc_usable, 'overall_status': 'GOOD' if doc_usable else 'DEGRADED', 'issues': [], 'metrics': {}},
            'selfie_quality': {'usable': selfie_usable, 'overall_status': 'GOOD' if selfie_usable else 'DEGRADED', 'issues': [], 'metrics': {}},
            'liveness': ad_hoc_liveness or {
                'status': liveness_status,
                'advisory_only': True,
                'validated_liveness': False,
                'explanation': 'Passive check explanation.',
            },
            'manual_review_required': not calibrated,
            'explanation': 'Pipeline explanation.',
            'probability_disclaimer': 'Cosine similarity is NOT a percentage probability of identity.',
            'stages': [],
            'processing_time_ms': 35,
        }
        with patch('ai.face_verification.get_face_pipeline', return_value=fake_pipe):
            selfie = SimpleUploadedFile('selfie.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
            return self.client.post(
                f'/api/face-verification/screenings/{self.screening_id}/verify/',
                {'selfie': selfie, 'consent_given': 'true', 'capture_source': capture_source, 'page': '1'},
                format='multipart',
            )

    def test_uncalibrated_high_and_low_similarity_presentation_and_override_safeguard(self):
        # 1. High raw similarity (0.8842) with uncalibrated threshold
        high_res = self._run_mocked_verify(
            sim=0.8842, calibrated=False,
            ver_status=FaceVerificationStatus.INCONCLUSIVE,
            liveness_status=LivenessStatus.LIVENESS_NOT_VERIFIED,
            capture_source='upload',
        )
        self.assertEqual(high_res.status_code, status.HTTP_201_CREATED)
        hv = high_res.data['data']['verification']
        self.assertEqual(hv['assessment_status'], 'HIGH SIMILARITY DETECTED')
        self.assertEqual(hv['similarity_interpretation'], 'HIGH SIMILARITY DETECTED (EXPERIMENTAL)')
        self.assertEqual(hv['calibration_status'], 'UNCALIBRATED')
        self.assertEqual(hv['decision_label'], 'PENDING REVIEW')
        self.assertAlmostEqual(hv['similarity_score'], 0.8842, places=4)
        self.assertIn('high facial embedding similarity', hv['assessment_explanation'].lower())
        self.assertIn('cannot independently establish identity', hv['assessment_explanation'])
        self.assertIn('experimental, uncalibrated', hv['probability_disclaimer'].lower())
        self.assertNotIn('88.42%', hv['assessment_explanation'])
        self.assertEqual(hv['liveness_display_status'], 'NOT VERIFIED — STATIC IMAGE')
        self.assertEqual(
            hv['liveness_display_explanation'],
            'Liveness not verified — a static image cannot establish physical presence.',
        )
        self.assertTrue(hv['requires_override_reason'])
        self.assertEqual(len(hv['pipeline_stages']), 9)

        # Manual override without reason MUST be rejected (400) for Approve/Reject
        for dec in ('APPROVED', 'REJECTED'):
            bad_rev = self.client.post(
                f'/api/face-verification/{hv["id"]}/review/',
                {'decision': dec, 'notes': '   '},
                format='json',
            )
            self.assertEqual(bad_rev.status_code, status.HTTP_400_BAD_REQUEST)

        # With explicit justification, override succeeds, audits manual_override=True, preserves AI output
        ok_rev = self.client.post(
            f'/api/face-verification/{hv["id"]}/review/',
            {'decision': 'APPROVED', 'notes': 'Verified in-person against secondary photo ID.'},
            format='json',
        )
        self.assertEqual(ok_rev.status_code, status.HTTP_200_OK)
        ov = ok_rev.data['data']['verification']
        self.assertEqual(ov['officer_review_decision'], 'APPROVED')
        self.assertEqual(ov['decision_label'], 'APPROVED')
        self.assertEqual(ov['verification_status'], FaceVerificationStatus.INCONCLUSIVE)
        self.assertEqual(ov['assessment_status'], 'HIGH SIMILARITY DETECTED')
        self.assertAlmostEqual(ov['similarity_score'], 0.8842, places=4)
        self.assertEqual(ov['reviewed_by_email'], self.user_a.email)
        audit = AuditLog.objects.filter(
            event_type=AuditEventType.FACE_VERIFICATION_REVIEWED, entity_id=hv['id']
        ).first()
        self.assertTrue(audit.metadata['manual_override'])
        self.assertEqual(audit.metadata['original_verification_status'], FaceVerificationStatus.INCONCLUSIVE)
        self.assertFalse(audit.metadata['original_threshold_calibrated'])

        # 2. Low raw similarity (0.1123) with uncalibrated threshold MUST stay LOW SIMILARITY DETECTED (never NO MATCH)
        low_res = self._run_mocked_verify(
            sim=0.1123, calibrated=False,
            ver_status=FaceVerificationStatus.INCONCLUSIVE,
            liveness_status=LivenessStatus.LIVENESS_NOT_VERIFIED,
            capture_source='upload',
        )
        lv = low_res.data['data']['verification']
        self.assertEqual(lv['assessment_status'], 'LOW SIMILARITY DETECTED')
        self.assertEqual(lv['similarity_interpretation'], 'LOW SIMILARITY DETECTED (EXPERIMENTAL)')
        self.assertEqual(lv['calibration_status'], 'UNCALIBRATED')

    def test_high_similarity_quality_tier_matrix(self):
        # A. Core reported bug: 0.9261 on legacy DEGRADED passport portrait (usable=False in old JSON,
        #    moderate metrics only) MUST present HIGH SIMILARITY – MANUAL REVIEW, NOT INSUFFICIENT EVIDENCE
        legacy_degraded_doc = {
            'usable': False,
            'overall_status': 'DEGRADED',
            'issues': ['Moderate brightness/glare on face region.'],
            'metrics': {
                'face_width': 112,
                'face_height': 148,
                'sharpness_laplacian': 31.2,
                'mean_brightness': 222.0,
                'overexposed_ratio': 0.24,
                'underexposed_ratio': 0.0,
                'yaw_ratio': 0.11,
            },
        }
        good_selfie = {
            'usable': True,
            'quality_tier': 'GOOD',
            'overall_status': 'GOOD',
            'issues': [],
            'metrics': {'face_width': 240, 'face_height': 290, 'sharpness_laplacian': 120.0, 'mean_brightness': 128.0, 'overexposed_ratio': 0.0, 'underexposed_ratio': 0.0, 'yaw_ratio': 0.05},
        }

        fake_pipe = MagicMock()
        fake_pipe.verify_bytes.return_value = {
            'verification_status': FaceVerificationStatus.INCONCLUSIVE,
            'model_name': 'face_recognition_sface_2021dec',
            'model_version': '2021dec',
            'detector_model': 'face_detection_yunet_2023mar',
            'similarity_metric': 'cosine',
            'similarity_score': 0.9261,
            'threshold_version': 'sface-cosine-exp-0.1-uncalibrated',
            'threshold_calibrated': False,
            'document_face': {'detected': True, 'face_count': 1, 'normalized_bbox': {'nx1': 0.1, 'ny1': 0.2, 'nx2': 0.3, 'ny2': 0.5}},
            'selfie_face': {'detected': True, 'face_count': 1, 'normalized_bbox': {'nx1': 0.2, 'ny1': 0.2, 'nx2': 0.6, 'ny2': 0.7}},
            'document_quality': legacy_degraded_doc,
            'selfie_quality': good_selfie,
            'liveness': {'status': LivenessStatus.LIVENESS_NOT_VERIFIED, 'advisory_only': True, 'validated_liveness': False},
            'manual_review_required': True,
            'explanation': 'High similarity observed.',
            'probability_disclaimer': 'Cosine similarity is NOT a percentage probability of identity.',
            'stages': [],
            'processing_time_ms': 38,
        }
        with patch('ai.face_verification.get_face_pipeline', return_value=fake_pipe):
            s = SimpleUploadedFile('same_person.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
            res = self.client.post(
                f'/api/face-verification/screenings/{self.screening_id}/verify/',
                {'selfie': s, 'consent_given': 'true', 'capture_source': 'upload'},
                format='multipart',
            )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        ver = res.data['data']['verification']
        self.assertEqual(ver['assessment_status'], 'HIGH SIMILARITY – MANUAL REVIEW')
        self.assertEqual(ver['similarity_interpretation'], 'HIGH SIMILARITY – MANUAL REVIEW (EXPERIMENTAL)')
        self.assertEqual(ver['document_quality_tier'], 'DEGRADED')
        self.assertEqual(ver['selfie_quality_tier'], 'GOOD')
        self.assertEqual(ver['decision_label'], 'PENDING REVIEW')
        self.assertEqual(ver['verification_status'], FaceVerificationStatus.INCONCLUSIVE)
        self.assertAlmostEqual(ver['similarity_score'], 0.9261, places=4)
        self.assertEqual(ver['calibration_status'], 'UNCALIBRATED')

        # B. Severely blurred or tiny portrait (< 32px) MUST still return INSUFFICIENT EVIDENCE
        fake_pipe.verify_bytes.return_value['document_quality'] = {
            'usable': False,
            'quality_tier': 'UNUSABLE',
            'overall_status': 'UNUSABLE',
            'metrics': {'face_width': 26, 'face_height': 30, 'sharpness_laplacian': 6.0, 'mean_brightness': 125.0},
        }
        with patch('ai.face_verification.get_face_pipeline', return_value=fake_pipe):
            s2 = SimpleUploadedFile('tiny_doc.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
            res2 = self.client.post(
                f'/api/face-verification/screenings/{self.screening_id}/verify/',
                {'selfie': s2, 'consent_given': 'true', 'capture_source': 'upload'},
                format='multipart',
            )
        ver2 = res2.data['data']['verification']
        self.assertEqual(ver2['assessment_status'], 'INSUFFICIENT EVIDENCE')
        self.assertEqual(ver2['similarity_interpretation'], 'INSUFFICIENT EVIDENCE')
        self.assertEqual(ver2['document_quality_tier'], 'UNUSABLE')

    def test_calibrated_thresholds_and_live_camera_evidence(self):
        # 1. Calibrated match with live camera evidence (advisory)
        m_res = self._run_mocked_verify(
            sim=0.71, calibrated=True,
            ver_status=FaceVerificationStatus.MATCH,
            liveness_status=LivenessStatus.LIVE_EVIDENCE,
            capture_source='camera',
        )
        mv = m_res.data['data']['verification']
        self.assertEqual(mv['assessment_status'], 'HIGH FACIAL SIMILARITY DETECTED')
        self.assertEqual(mv['similarity_interpretation'], 'ABOVE MATCH THRESHOLD')
        self.assertEqual(mv['calibration_status'], 'CALIBRATED')
        self.assertEqual(mv['liveness_display_status'], 'ADVISORY — LIVE EVIDENCE')
        self.assertFalse(mv['requires_override_reason'])

        # 2. Below threshold (different person)
        nm_res = self._run_mocked_verify(
            sim=0.15, calibrated=True,
            ver_status=FaceVerificationStatus.NO_MATCH,
            liveness_status=LivenessStatus.LIVE_EVIDENCE,
            capture_source='camera',
        )
        nmv = nm_res.data['data']['verification']
        self.assertEqual(nmv['assessment_status'], 'BELOW MATCH THRESHOLD')
        self.assertEqual(nmv['similarity_interpretation'], 'BELOW MATCH THRESHOLD')

        # 3. Static upload + high similarity MUST decouple similarity from liveness
        nv_res = self._run_mocked_verify(
            sim=0.65, calibrated=True,
            ver_status=FaceVerificationStatus.LIVENESS_NOT_VERIFIED,
            liveness_status=LivenessStatus.LIVENESS_NOT_VERIFIED,
            capture_source='upload',
        )
        nvv = nv_res.data['data']['verification']
        self.assertEqual(nvv['assessment_status'], 'HIGH FACIAL SIMILARITY DETECTED')
        self.assertEqual(nvv['similarity_interpretation'], 'ABOVE MATCH THRESHOLD')
        self.assertEqual(nvv['liveness_display_status'], 'NOT VERIFIED — STATIC IMAGE')
        self.assertEqual(
            nvv['liveness_display_explanation'],
            'Liveness not verified — a static image cannot establish physical presence.',
        )

    def test_decoupled_09318_regression_and_boundary_cases(self):
        # Exact reported scenario: 0.9318 vs 0.363 calibrated, degraded-usable doc, good selfie,
        # static upload -> DB verification_status='LIVENESS_NOT_VERIFIED', officer ESCALATED
        degraded_doc = {
            'usable': True,
            'quality_tier': 'DEGRADED',
            'overall_status': 'DEGRADED',
            'metrics': {'face_width': 112, 'face_height': 142, 'sharpness_laplacian': 30.0, 'mean_brightness': 222.0, 'overexposed_ratio': 0.22, 'underexposed_ratio': 0.0, 'yaw_ratio': 0.1},
        }
        good_selfie = {
            'usable': True,
            'quality_tier': 'GOOD',
            'overall_status': 'GOOD',
            'metrics': {'face_width': 250, 'face_height': 300, 'sharpness_laplacian': 120.0, 'mean_brightness': 128.0, 'overexposed_ratio': 0.0, 'underexposed_ratio': 0.0, 'yaw_ratio': 0.05},
        }
        with patch.dict('os.environ', {'VERISHIELD_FACE_MATCH_THRESHOLD': '0.363', 'VERISHIELD_FACE_NO_MATCH_THRESHOLD': '0.25'}):
            fake_pipe = MagicMock()
            fake_pipe.verify_bytes.return_value = {
                'verification_status': FaceVerificationStatus.LIVENESS_NOT_VERIFIED,
                'model_name': 'face_recognition_sface_2021dec',
                'model_version': '2021dec',
                'detector_model': 'face_detection_yunet_2023mar',
                'similarity_metric': 'cosine',
                'similarity_score': 0.9318,
                'threshold_version': 'sface-opencv-zoo-lfw-ref-0.363',
                'threshold_calibrated': True,
                'document_face': {'detected': True, 'face_count': 1},
                'selfie_face': {'detected': True, 'face_count': 1},
                'document_quality': degraded_doc,
                'selfie_quality': good_selfie,
                'liveness': {'status': LivenessStatus.LIVENESS_NOT_VERIFIED, 'advisory_only': True, 'validated_liveness': False},
                'manual_review_required': True,
                'explanation': 'Positive similarity.',
                'probability_disclaimer': 'Cosine similarity is NOT a percentage probability of identity.',
                'stages': [],
                'processing_time_ms': 463,
            }
            with patch('ai.face_verification.get_face_pipeline', return_value=fake_pipe):
                s = SimpleUploadedFile('passport_match.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
                res = self.client.post(
                    f'/api/face-verification/screenings/{self.screening_id}/verify/',
                    {'selfie': s, 'consent_given': 'true', 'capture_source': 'upload'},
                    format='multipart',
                )
            vid = res.data['data']['verification']['id']
            v = res.data['data']['verification']
            self.assertEqual(v['assessment_status'], 'HIGH FACIAL SIMILARITY DETECTED')
            self.assertEqual(v['similarity_interpretation'], 'ABOVE MATCH THRESHOLD')
            self.assertNotIn('BORDERLINE', v['similarity_interpretation'])
            self.assertAlmostEqual(v['match_threshold'], 0.363, places=3)
            self.assertEqual(v['document_quality_label'], 'DEGRADED (USABLE)')
            self.assertEqual(v['selfie_quality_label'], 'GOOD')
            self.assertEqual(v['liveness_display_status'], 'NOT VERIFIED — STATIC IMAGE')
            self.assertEqual(v['decision_label'], 'PENDING REVIEW')
            self.assertIn('exceeds the configured calibrated match threshold', v['assessment_explanation'])
            self.assertIn('moderate quality degradation', v['assessment_explanation'])
            self.assertIn('Static-image liveness has not been verified', v['assessment_explanation'])

            smap = {st['key']: st['status'] for st in v['pipeline_stages']}
            self.assertEqual(len(v['pipeline_stages']), 9)
            self.assertEqual(smap['similarity_analysis'], 'ABOVE_MATCH_THRESHOLD')
            self.assertEqual(smap['liveness_assessment'], 'NOT_VERIFIED')
            self.assertEqual(smap['officer_review'], 'PENDING_REVIEW')
            self.assertEqual(
                v['pipeline_summary'],
                {
                    'total_technical': 8,
                    'assessed': 8,
                    'passed': 5,
                    'warnings': 2,
                    'unverified': 1,
                    'not_completed': 0,
                },
            )
            self.assertNotIn('uncalibrated', v['probability_disclaimer'].lower())
            self.assertIn('mathematical embedding similarity metric', v['probability_disclaimer'])

            # Officer ESCALATED must NEVER rewrite similarity interpretation or score
            esc = self.client.post(
                f'/api/face-verification/{vid}/review/',
                {'decision': 'ESCALATED', 'notes': 'Secondary liveness check requested.'},
                format='json',
            )
            ev = esc.data['data']['verification']
            self.assertEqual(ev['decision_label'], 'ESCALATED / MANUAL REVIEW')
            self.assertEqual(ev['similarity_interpretation'], 'ABOVE MATCH THRESHOLD')
            self.assertEqual(ev['liveness_display_status'], 'NOT VERIFIED — STATIC IMAGE')
            self.assertAlmostEqual(ev['similarity_score'], 0.9318, places=4)
            esmap = {st['key']: st['status'] for st in ev['pipeline_stages']}
            self.assertEqual(esmap['officer_review'], 'ESCALATED')
            self.assertEqual(esmap['similarity_analysis'], 'ABOVE_MATCH_THRESHOLD')

            # Officer APPROVED after valid review preserves AI interpretation
            app = self.client.post(
                f'/api/face-verification/{vid}/review/',
                {'decision': 'APPROVED', 'notes': 'Confirmed subject identity in person.'},
                format='json',
            )
            av = app.data['data']['verification']
            self.assertEqual(av['decision_label'], 'APPROVED')
            self.assertEqual(av['similarity_interpretation'], 'ABOVE MATCH THRESHOLD')

            # Boundary cases around 0.363 and 0.25
            b_exact = self._run_mocked_verify(sim=0.363, calibrated=True, ver_status=FaceVerificationStatus.LIVENESS_NOT_VERIFIED, liveness_status=LivenessStatus.LIVENESS_NOT_VERIFIED)
            self.assertEqual(b_exact.data['data']['verification']['similarity_interpretation'], 'ABOVE MATCH THRESHOLD')
            b_border = self._run_mocked_verify(sim=0.3629, calibrated=True, ver_status=FaceVerificationStatus.INCONCLUSIVE, liveness_status=LivenessStatus.LIVENESS_NOT_VERIFIED)
            self.assertEqual(b_border.data['data']['verification']['similarity_interpretation'], 'UNCERTAIN / BORDERLINE')
            b_low = self._run_mocked_verify(sim=0.25, calibrated=True, ver_status=FaceVerificationStatus.NO_MATCH, liveness_status=LivenessStatus.LIVENESS_NOT_VERIFIED)
            self.assertEqual(b_low.data['data']['verification']['similarity_interpretation'], 'BELOW MATCH THRESHOLD')

    def test_missing_model_weights_and_failed_inference(self):
        miss_pipe = MagicMock()
        miss_pipe.verify_bytes.side_effect = FaceModelUnavailableError('SFace SHA-256 mismatch during load.')
        with patch('ai.face_verification.get_face_pipeline', return_value=miss_pipe):
            selfie = SimpleUploadedFile('s1.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
            res_503 = self.client.post(
                f'/api/face-verification/screenings/{self.screening_id}/verify/',
                {'selfie': selfie, 'consent_given': 'true', 'capture_source': 'camera'},
                format='multipart',
            )
        self.assertEqual(res_503.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        fv_503 = res_503.data['errors']['verification']
        self.assertEqual(fv_503['assessment_status'], 'PROCESSING FAILED')
        self.assertEqual(fv_503['liveness_display_status'], 'LIVENESS UNAVAILABLE')

        boom_pipe = MagicMock()
        boom_pipe.verify_bytes.side_effect = RuntimeError('Unexpected inference crash')
        with patch('ai.face_verification.get_face_pipeline', return_value=boom_pipe):
            selfie = SimpleUploadedFile('s2.jpg', _make_img_bytes('JPEG'), content_type='image/jpeg')
            res_422 = self.client.post(
                f'/api/face-verification/screenings/{self.screening_id}/verify/',
                {'selfie': selfie, 'consent_given': 'true', 'capture_source': 'upload'},
                format='multipart',
            )
        self.assertEqual(res_422.status_code, status.HTTP_422_UNPROCESSABLE_ENTITY)
        fv_422 = res_422.data['errors']['verification']
        self.assertEqual(fv_422['assessment_status'], 'PROCESSING FAILED')
        self.assertNotIn('Unexpected inference crash', fv_422['error_message'])
