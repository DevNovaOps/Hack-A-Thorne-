"""Comprehensive tests for unified Screening Reports, Enterprise PDF generation, JSON export, and privacy."""

import hashlib
import json
import sys
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pymupdf
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.audit.models import AuditEventType, AuditLog
from apps.documents.models import Document, DocumentType
from apps.face_verification.models import FaceVerification, FaceVerificationStatus, LivenessStatus
from apps.forensics.models import (
    AIForensicAnalysis,
    AIForensicAssessment,
    AIForensicStatus,
    ForensicAnalysis,
    ForensicAnalysisStatus,
    ForensicDetectionType,
    ForensicFinding,
    ForensicFindingStatus,
    ForensicSeverity,
)
from apps.forensics.services.evidence import save_evidence_image
from apps.ocr.models import (
    ClassificationStatus,
    ExtractedField,
    FieldExtractionStatus,
    OCRJob,
    OCRJobStatus,
    OCRResult,
)
from apps.reports.models import ScreeningReportRecord
from apps.risk_assessment.services.risk_engine import calculate_risk_assessment
from apps.screenings.models import Screening
from apps.validation.models import DocumentValidationResult, ValidationSeverity, ValidationStatus

User = get_user_model()


class ScreeningReportsAndPDFTests(APITestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            email='rep.a@verishield.gov',
            full_name='Report Officer A',
            password='StrongPassword!2026',
        )
        self.user_b = User.objects.create_user(
            email='rep.b@verishield.gov',
            full_name='Report Officer B',
            password='StrongPassword!2026',
        )
        self.client.force_authenticate(user=self.user_a)
        self.doc = Document.objects.create(
            user=self.user_a,
            document_type=DocumentType.PASSPORT,
            document_number='Z9876543',
            original_filename='synthetic_passport.pdf',
            stored_filename='synthetic_passport_priv.pdf',
            file_path='private/documents/synthetic_passport_priv.pdf',
            file_size=4096,
            mime_type='application/pdf',
        )
        self.screening = Screening.objects.create(user=self.user_a, document=self.doc)

    def _populate_full_case(self, *, many_validation_rules: int = 0):
        job = OCRJob.objects.create(document=self.doc, screening=self.screening, user=self.user_a, status=OCRJobStatus.COMPLETED, engine_name='RapidOCR-PPOCRv5')
        ocr = OCRResult.objects.create(
            job=job,
            document=self.doc,
            detected_document_type=DocumentType.PASSPORT,
            classification_status=ClassificationStatus.CLASSIFIED,
            classification_confidence=Decimal('96.00'),
            average_confidence=Decimal('94.20'),
            detected_language_name='English',
            detected_script='LATIN',
        )
        ExtractedField.objects.create(
            ocr_result=ocr, field_name='full_name', field_label='Full Name',
            extracted_value='SYNTHETIC HOLDER', extraction_status=FieldExtractionStatus.EXTRACTED, confidence=Decimal('97.5'),
        )
        ExtractedField.objects.create(
            ocr_result=ocr, field_name='passport_number', field_label='Passport Number',
            extracted_value='Z9876543', extraction_status=FieldExtractionStatus.EXTRACTED, confidence=Decimal('98.1'),
        )
        ExtractedField.objects.create(
            ocr_result=ocr, field_name='aadhaar_number', field_label='Aadhaar Number',
            extracted_value='987654321098', extraction_status=FieldExtractionStatus.EXTRACTED, confidence=Decimal('95.0'),
        )
        DocumentValidationResult.objects.create(
            document=self.doc, ocr_result=ocr, screening=self.screening, user=self.user_a, version=1,
            rule_id='DATE_EXPIRY_CHECK', rule_label='Expiry Date Check',
            validation_status=ValidationStatus.PASS, severity=ValidationSeverity.LOW, explanation='Expiry date is valid.',
        )
        for i in range(many_validation_rules):
            DocumentValidationResult.objects.create(
                document=self.doc, ocr_result=ocr, screening=self.screening, user=self.user_a, version=1,
                rule_id=f'SYN_RULE_{i}', rule_label=f'Synthetic Rule {i}',
                validation_status=ValidationStatus.PASS, severity=ValidationSeverity.LOW,
                explanation=f'Synthetic pagination test rule {i} verified successfully.',
            )
        fa = ForensicAnalysis.objects.create(
            document=self.doc, screening=self.screening, ocr_result=ocr, user=self.user_a,
            version=1, status=ForensicAnalysisStatus.POTENTIAL_ANOMALY, summary={'analyzed_page': 1},
        )
        ForensicFinding.objects.create(
            analysis=fa, detection_type=ForensicDetectionType.COPY_MOVE,
            status=ForensicFindingStatus.POTENTIAL_ANOMALY, severity=ForensicSeverity.HIGH,
            title='Potential copy-move duplication', description='Synthetic duplicated pattern detected for manual review.',
        )
        AIForensicAnalysis.objects.create(
            document=self.doc, screening=self.screening, user=self.user_a, version=1, page_num=1,
            model_name='trufor', model_version='v1.0-cvpr2023', status=AIForensicStatus.COMPLETED,
            assessment=AIForensicAssessment.POTENTIAL_ANOMALY, manipulation_score=Decimal('0.71000'),
        )
        fv = FaceVerification.objects.create(
            screening=self.screening, document=self.doc, user=self.user_a, version=1,
            capture_source='upload', consent_given=True,
            verification_status=FaceVerificationStatus.LIVENESS_NOT_VERIFIED,
            model_name='face_recognition_sface_2021dec', detector_model='face_detection_yunet_2023mar',
            similarity_score=Decimal('0.93180'), threshold_calibrated=True,
            liveness_status=LivenessStatus.LIVENESS_NOT_VERIFIED,
            document_face={'detected': True, 'face_count': 1},
            selfie_face={'detected': True, 'face_count': 1},
            document_quality={'usable': True, 'quality_tier': 'DEGRADED', 'overall_status': 'DEGRADED', 'metrics': {'face_width': 110, 'face_height': 140, 'sharpness_laplacian': 30.0, 'mean_brightness': 220.0}},
            selfie_quality={'usable': True, 'quality_tier': 'GOOD', 'overall_status': 'GOOD', 'metrics': {'face_width': 240, 'face_height': 290, 'sharpness_laplacian': 120.0, 'mean_brightness': 128.0}},
            officer_review_decision='APPROVED',
            officer_review_notes='Confirmed in person.',
            reviewed_by=self.user_a,
        )
        risk = calculate_risk_assessment(screening=self.screening, user=self.user_a)
        return ocr, fa, fv, risk

    def test_empty_screening_report_never_says_not_implemented(self):
        res = self.client.get(f'/api/reports/screenings/{self.screening.id}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        rep = res.data['data']['report']
        self.assertEqual(len(rep['pipeline']), 8)
        pmap = {s['key']: s['status'] for s in rep['pipeline']}
        self.assertEqual(pmap['upload'], 'COMPLETED')
        self.assertEqual(pmap['ocr'], 'NOT_STARTED')
        self.assertEqual(pmap['validation'], 'NOT_STARTED')
        self.assertEqual(pmap['forensics'], 'NOT_STARTED')
        self.assertEqual(pmap['biometrics'], 'NOT_STARTED')
        self.assertEqual(pmap['risk'], 'NOT_STARTED')
        self.assertEqual(pmap['report'], 'COMPLETED')
        self.assertNotIn('not implemented', json.dumps(rep).lower())

    def test_full_report_masking_pdf_parsing_json_export_and_security(self):
        _, _, _, risk = self._populate_full_case()

        # 1. Web report JSON
        web_res = self.client.get(f'/api/reports/screenings/{self.screening.id}/')
        self.assertEqual(web_res.status_code, status.HTTP_200_OK)
        rep = web_res.data['data']['report']
        self.assertEqual(rep['metadata']['case_number'], self.screening.case_number)
        self.assertEqual(rep['subject_document']['masked_document_number'], '••••6543')
        self.assertEqual(rep['biometrics']['similarity_interpretation'], 'ABOVE MATCH THRESHOLD')
        self.assertEqual(rep['biometrics']['liveness_display_status'], 'NOT VERIFIED — STATIC IMAGE')
        self.assertEqual(rep['biometrics']['officer_decision'], 'APPROVED')
        self.assertEqual(rep['risk_assessment']['risk_index'], float(risk.risk_index))
        # Ensure ZERO full sensitive numbers or private filesystem paths leaked
        web_raw = json.dumps(rep)
        self.assertNotIn('Z9876543', web_raw)
        self.assertNotIn('987654321098', web_raw)
        self.assertNotIn('synthetic_passport_priv.pdf', web_raw)
        # Ensure no raw embedding vectors/arrays are ever serialized
        self.assertNotIn('face_embedding', web_raw.lower())
        self.assertNotIn('"embedding":', web_raw.lower())
        self.assertNotIn('"embeddings":', web_raw.lower())

        # 2. Enterprise Server-Side PDF generation & PyMuPDF parsing verification
        pdf_res = self.client.get(f'/api/reports/screenings/{self.screening.id}/pdf/')
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        self.assertEqual(pdf_res['Content-Type'], 'application/pdf')
        self.assertIn(f'VeriShield_Screening_Report_{self.screening.case_number}_v1.pdf', pdf_res['Content-Disposition'])
        self.assertEqual(pdf_res['X-Content-Type-Options'], 'nosniff')
        self.assertIn('no-store', pdf_res['Cache-Control'])

        pdf_bytes = pdf_res.content
        expected_sha = hashlib.sha256(pdf_bytes).hexdigest()
        self.assertEqual(pdf_res['X-Report-SHA256'], expected_sha)
        self.assertEqual(pdf_res['X-Report-Version'], '1')
        self.assertTrue(pdf_bytes.startswith(b'%PDF-'), 'Output must begin with %PDF- signature')
        with pymupdf.open(stream=pdf_bytes, filetype='pdf') as pdf_doc:
            page_count = pdf_doc.page_count
            self.assertGreaterEqual(page_count, 5)
            full_text = '\n'.join(page.get_text() for page in pdf_doc)

        rec = ScreeningReportRecord.objects.filter(screening=self.screening, report_format='PDF').first()
        self.assertIsNotNone(rec)
        self.assertEqual(rec.pdf_sha256, expected_sha)
        self.assertIn(rec.report_id, full_text)
        self.assertIn(self.screening.case_number, full_text)
        self.assertIn(f'{float(risk.risk_index):.1f}', full_text)
        self.assertIn(f'Page 1 of {page_count}', full_text)
        self.assertIn(f'Page {page_count} of {page_count}', full_text)
        self.assertNotIn('Z9876543', full_text)
        self.assertNotIn('987654321098', full_text)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.REPORT_GENERATED, entity_id=str(rec.id)).exists())
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.REPORT_PDF_DOWNLOADED, entity_id=str(rec.id)).exists())

        # 3. Structured JSON export download
        json_res = self.client.get(f'/api/reports/screenings/{self.screening.id}/export/')
        self.assertEqual(json_res.status_code, status.HTTP_200_OK)
        self.assertIn('application/json', json_res['Content-Type'])
        exported = json.loads(json_res.content.decode('utf-8'))
        self.assertEqual(exported['risk_assessment']['risk_index'], float(risk.risk_index))
        self.assertNotIn('Z9876543', json_res.content.decode('utf-8'))
        self.assertNotIn('987654321098', json_res.content.decode('utf-8'))
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.REPORT_JSON_EXPORTED).exists())

        # 4. Report history & re-download endpoint
        hist_res = self.client.get(f'/api/reports/screenings/{self.screening.id}/history/')
        self.assertEqual(len(hist_res.data['data']['history']), 2)
        dl_res = self.client.get(f'/api/reports/{rec.id}/download/')
        self.assertEqual(dl_res.status_code, status.HTTP_200_OK)
        self.assertTrue(dl_res.content.startswith(b'%PDF-'))

        # 5. Access control (cross-user 403 & unauthenticated 401)
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.get(f'/api/reports/screenings/{self.screening.id}/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/reports/screenings/{self.screening.id}/pdf/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/reports/screenings/{self.screening.id}/export/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/reports/{rec.id}/download/').status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(f'/api/reports/screenings/{self.screening.id}/pdf/').status_code, status.HTTP_401_UNAUTHORIZED)

    def test_large_multipage_pdf_paginates_cleanly(self):
        self._populate_full_case(many_validation_rules=45)
        pdf_res = self.client.get(f'/api/reports/screenings/{self.screening.id}/pdf/')
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        with pymupdf.open(stream=pdf_res.content, filetype='pdf') as pdf_doc:
            self.assertGreaterEqual(pdf_doc.page_count, 5)
            text = '\n'.join(p.get_text() for p in pdf_doc)
            self.assertIn('Synthetic Rule 44', text)

    def test_multilingual_unicode_pdf_hindi_gujarati_arabic(self):
        ocr, fa, _, _ = self._populate_full_case()
        ExtractedField.objects.create(
            ocr_result=ocr, field_name='nationality', field_label='Nationality (Multilingual)',
            extracted_value='भारतीय / ભારતીય / جواز سفر', extraction_status=FieldExtractionStatus.EXTRACTED, confidence=Decimal('91.0'),
        )
        # Attach a synthetic private forensic overlay thumbnail and verify it embeds without leaking path
        synth_img = np.full((120, 180, 3), 80, dtype=np.uint8)
        rel_path = save_evidence_image(fa.id, 'copy_move_overlay', synth_img)
        fa.evidence_paths = {'copy_move_overlay': rel_path}
        fa.save(update_fields=['evidence_paths'])

        pdf_res = self.client.get(f'/api/reports/screenings/{self.screening.id}/pdf/')
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        with pymupdf.open(stream=pdf_res.content, filetype='pdf') as pdf_doc:
            text = '\n'.join(p.get_text() for p in pdf_doc)
            img_count = sum(len(p.get_images()) for p in pdf_doc)
            self.assertGreaterEqual(img_count, 1, 'Expected embedded forensic overlay thumbnail in PDF')
            self.assertIn('Nationality (Multilingual)', text)
            self.assertNotIn(rel_path, text)

    def test_stale_report_detection_after_outdated_methodology(self):
        _, _, _, risk = self._populate_full_case()
        risk.scoring_version = 'verishield-risk-v1.0-provisional'
        risk.save(update_fields=['scoring_version'])

        web_res = self.client.get(f'/api/reports/screenings/{self.screening.id}/')
        self.assertEqual(web_res.status_code, status.HTTP_200_OK)
        meta = web_res.data['data']['report']['metadata']
        self.assertTrue(meta['is_stale'])
        self.assertTrue(any('previous scoring methodology' in r.lower() for r in meta['stale_reasons']))

        pdf_res = self.client.get(f'/api/reports/screenings/{self.screening.id}/pdf/')
        self.assertEqual(pdf_res.status_code, status.HTTP_200_OK)
        with pymupdf.open(stream=pdf_res.content, filetype='pdf') as pdf_doc:
            cover_text = pdf_doc[0].get_text()
            self.assertIn('OUTDATED / STALE REPORT NOTICE', cover_text)
