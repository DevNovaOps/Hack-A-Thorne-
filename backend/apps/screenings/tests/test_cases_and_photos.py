"""Integration tests for secure screening selfie serving, enriched cases, ID routing, and pagination."""

import io
import sys
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from django.contrib.auth import get_user_model
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from apps.documents.models import Document, DocumentType
from apps.face_verification.models import FaceVerification, FaceVerificationStatus, LivenessStatus
from apps.face_verification.services import _save_private_selfie
from apps.ocr.models import ClassificationStatus, ExtractedField, FieldExtractionStatus, OCRJob, OCRJobStatus, OCRResult
from apps.risk_assessment.services.risk_engine import calculate_risk_assessment
from apps.screenings.models import Screening

User = get_user_model()


def _make_jpeg_bytes(color=(120, 40, 200)) -> bytes:
    im = Image.new('RGB', (160, 200), color)
    buf = io.BytesIO()
    im.save(buf, format='JPEG', quality=90)
    return buf.getvalue()


class CasesAndPersonPhotoTests(APITestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(email='case.a@verishield.gov', full_name='Case Officer A', password='StrongPassword!2026')
        self.user_b = User.objects.create_user(email='case.b@verishield.gov', full_name='Case Officer B', password='StrongPassword!2026')
        self.client.force_authenticate(user=self.user_a)

        self.doc_a = Document.objects.create(
            user=self.user_a,
            document_type=DocumentType.PASSPORT,
            document_number='SP009988',
            original_filename='passport_scan_2.pdf',
            stored_filename='passport_scan_2_priv.pdf',
            file_path='documents/passport_scan_2_priv.pdf',
            file_size=2048,
            mime_type='application/pdf',
        )
        self.screening_a = Screening.objects.create(user=self.user_a, document=self.doc_a)

        self.doc_no_photo = Document.objects.create(
            user=self.user_a,
            document_type=DocumentType.VISA,
            original_filename='visa_no_selfie.pdf',
            stored_filename='visa_no_selfie_priv.pdf',
            file_path='documents/visa_no_selfie_priv.pdf',
            file_size=1024,
            mime_type='application/pdf',
        )
        self.screening_no_photo = Screening.objects.create(user=self.user_a, document=self.doc_no_photo)

        # Attach real OCR name + masked doc number to screening_a
        job = OCRJob.objects.create(document=self.doc_a, screening=self.screening_a, user=self.user_a, status=OCRJobStatus.COMPLETED)
        ocr = OCRResult.objects.create(
            job=job,
            document=self.doc_a,
            detected_document_type=DocumentType.PASSPORT,
            classification_status=ClassificationStatus.CLASSIFIED,
            average_confidence=Decimal('94.0'),
        )
        ExtractedField.objects.create(
            ocr_result=ocr, field_name='full_name', field_label='Full Name',
            extracted_value='GARIMA THAPLIYAL', extraction_status=FieldExtractionStatus.EXTRACTED,
        )
        ExtractedField.objects.create(
            ocr_result=ocr, field_name='passport_number', field_label='Passport Number',
            extracted_value='SP009988', extraction_status=FieldExtractionStatus.EXTRACTED,
        )

        # Attach real persisted selfie to screening_a
        fv = FaceVerification.objects.create(
            screening=self.screening_a,
            document=self.doc_a,
            user=self.user_a,
            version=1,
            consent_given=True,
            capture_source='upload',
            verification_status=FaceVerificationStatus.LIVENESS_NOT_VERIFIED,
            liveness_status=LivenessStatus.LIVENESS_NOT_VERIFIED,
            similarity_score=Decimal('0.91000'),
            threshold_calibrated=True,
            document_face={'detected': True, 'face_count': 1},
            selfie_face={'detected': True, 'face_count': 1},
            document_quality={'usable': True, 'quality_tier': 'GOOD'},
            selfie_quality={'usable': True, 'quality_tier': 'GOOD'},
        )
        fv.selfie_storage_path = _save_private_selfie(fv.id, _make_jpeg_bytes(), 'jpg')
        fv.save(update_fields=['selfie_storage_path'])
        calculate_risk_assessment(screening=self.screening_a, user=self.user_a)

    def test_case_list_uses_real_ocr_name_masked_doc_and_selfie_photo_url(self):
        res = self.client.get('/api/cases/?page=1&page_size=10')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        cases = res.data['data']['cases']
        self.assertEqual(len(cases), 2)
        self.assertEqual(res.data['data']['pagination']['total'], 2)

        by_num = {c['case_number']: c for c in cases}
        ca = by_num[self.screening_a.case_number]
        self.assertEqual(ca['subject_name'], 'GARIMA THAPLIYAL')
        self.assertEqual(ca['masked_document_number'], '••••9988')
        self.assertNotIn('SP009988', ca['masked_document_number'])
        self.assertTrue(ca['selfie_available'])
        self.assertEqual(ca['photo_source'], 'SELFIE')
        self.assertEqual(ca['photo_url'], f'/api/screenings/{self.screening_a.id}/photo/')
        self.assertEqual(ca['risk_assessment_status'], 'CALCULATED')
        self.assertEqual(ca['risk_classification'], 'LOW')
        self.assertEqual(ca['officer_decision'], 'PENDING')

        cb = by_num[self.screening_no_photo.case_number]
        self.assertFalse(cb['selfie_available'])
        self.assertEqual(cb['photo_source'], 'NONE')
        self.assertIsNone(cb['photo_url'])
        self.assertEqual(cb['risk_assessment_status'], 'NOT_CALCULATED')

    def test_secure_person_photo_endpoint_and_isolation(self):
        # Owner gets JPEG selfie thumbnail with X-Photo-Source: SELFIE
        ok_res = self.client.get(f'/api/screenings/{self.screening_a.id}/photo/?thumb=1')
        self.assertEqual(ok_res.status_code, status.HTTP_200_OK)
        self.assertEqual(ok_res['Content-Type'], 'image/jpeg')
        self.assertEqual(ok_res['X-Photo-Source'], 'SELFIE')
        self.assertEqual(ok_res['X-Content-Type-Options'], 'nosniff')
        self.assertIn('no-store', ok_res['Cache-Control'])
        self.assertTrue(ok_res.content.startswith(b'\xff\xd8'))

        # Screening without selfie or portrait returns honest 404
        missing_res = self.client.get(f'/api/screenings/{self.screening_no_photo.id}/photo/')
        self.assertEqual(missing_res.status_code, status.HTTP_404_NOT_FOUND)

        # Cross-user 403 & unauth 401
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.get(f'/api/screenings/{self.screening_a.id}/photo/').status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(f'/api/screenings/{self.screening_a.id}/photo/').status_code, status.HTTP_401_UNAUTHORIZED)

    def test_case_details_resolves_by_case_number_and_uuid_and_handles_missing_id(self):
        # Lookup by canonical case_number
        r1 = self.client.get(f'/api/cases/{self.screening_a.case_number}/')
        self.assertEqual(r1.status_code, status.HTTP_200_OK)
        self.assertEqual(r1.data['data']['case']['id'], str(self.screening_a.id))
        self.assertIn('details', r1.data['data'])
        self.assertIn('watchlist_matches', r1.data['data'])
        self.assertEqual(r1.data['data']['details']['subject_document']['photo_source'], 'SELFIE')

        # Lookup by UUID
        r2 = self.client.get(f'/api/cases/{self.screening_a.id}/')
        self.assertEqual(r2.status_code, status.HTTP_200_OK)
        self.assertEqual(r2.data['data']['case']['case_number'], self.screening_a.case_number)

        # Invalid mock case ID returns 404
        r_missing = self.client.get('/api/cases/CS-2025-0142/')
        self.assertEqual(r_missing.status_code, status.HTTP_404_NOT_FOUND)

        # Cross-user 403
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.get(f'/api/cases/{self.screening_a.case_number}/').status_code, status.HTTP_403_FORBIDDEN)
