"""Regression tests for centralized ISO 3166-1 alpha-3 OCR-tolerant nationality normalization."""

from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.documents.models import Document, DocumentType
from apps.ocr.models import (
    ClassificationStatus,
    ExtractedField,
    FieldExtractionStatus,
    OCRJob,
    OCRJobStatus,
    OCRResult,
)
from apps.ocr.services.nationality import compare_nationalities, normalize_nationality
from apps.screenings.models import Screening
from apps.validation.models import ValidationStatus
from apps.validation.services.engine import validate_document_ocr

User = get_user_model()


class NationalityNormalizationTests(TestCase):
    def test_exact_and_alias_equivalents_match(self):
        for vis in ('INDIAN', 'INDIA', 'IND', 'BHARATIYA', 'भारतीय', 'indian'):
            res = compare_nationalities(vis, 'IND')
            self.assertEqual(res['result'], 'PASS', f'Failed for {vis}')
            self.assertFalse(res['ocr_noise_warning'], f'Unexpected noise warning for {vis}')
            self.assertEqual(res['visual']['canonical_name'], 'INDIA')
            self.assertEqual(res['mrz']['canonical_name'], 'INDIA')

        self.assertEqual(compare_nationalities('FRENCH', 'FRA')['result'], 'PASS')
        self.assertEqual(compare_nationalities('UNITED KINGDOM', 'GBR')['result'], 'PASS')
        self.assertEqual(compare_nationalities('DEUTSCH', 'D')['result'], 'PASS')

    def test_ocr_noise_alongside_single_valid_nationality_passes_with_warning(self):
        res = compare_nationalities('HRA/INDIAN', 'IND')
        self.assertEqual(res['result'], 'PASS')
        self.assertTrue(res['ocr_noise_warning'])
        self.assertEqual(res['visual']['original'], 'HRA/INDIAN')
        self.assertEqual(res['visual']['canonical_name'], 'INDIA')
        self.assertEqual(res['visual']['normalized_code'], 'IND')
        self.assertEqual(res['visual']['noise_tokens'], ['HRA'])
        self.assertIn('OCR noise warning', res['explanation'])
        self.assertIn('HRA', res['explanation'])

    def test_genuine_mismatch_and_conflicting_tokens_fail(self):
        mismatch = compare_nationalities('AMERICAN', 'IND')
        self.assertEqual(mismatch['result'], 'FAIL')
        self.assertEqual(mismatch['visual']['canonical_name'], 'UNITED STATES')
        self.assertEqual(mismatch['mrz']['canonical_name'], 'INDIA')

        # Never silently discard contradictory recognized nationality tokens
        conflict = compare_nationalities('USA/INDIAN', 'IND')
        self.assertEqual(conflict['result'], 'FAIL')
        self.assertEqual(conflict['visual']['status'], 'CONFLICT')

    def test_unknown_and_missing_nationalities(self):
        unk = compare_nationalities('XYZQW', 'IND')
        self.assertEqual(unk['result'], 'NEEDS_REVIEW')
        self.assertEqual(normalize_nationality('XYZQW')['status'], 'UNKNOWN')

        miss = compare_nationalities('', 'IND')
        self.assertEqual(miss['result'], 'INSUFFICIENT_EVIDENCE')
        self.assertEqual(normalize_nationality('')['status'], 'MISSING')

    def test_validation_engine_preserves_original_ocr_and_passes_hra_indian(self):
        user = User.objects.create_user(
            email='nat.val@verishield.gov',
            full_name='Nat Officer',
            password='StrongPassword!2026',
        )
        doc = Document.objects.create(
            user=user,
            document_type=DocumentType.PASSPORT,
            original_filename='passport.pdf',
            stored_filename='passport_stored.pdf',
            file_path='documents/passport_stored.pdf',
            file_size=1024,
            mime_type='application/pdf',
        )
        Screening.objects.create(user=user, document=doc)
        job = OCRJob.objects.create(document=doc, user=user, status=OCRJobStatus.COMPLETED)
        ocr = OCRResult.objects.create(
            job=job,
            document=doc,
            detected_document_type=DocumentType.PASSPORT,
            classification_status=ClassificationStatus.CLASSIFIED,
            average_confidence=92.5,
            mrz_detected=True,
            mrz_data={
                'detected': True,
                'malformed': False,
                'format': 'TD3',
                'document_number': 'Z1234567',
                'full_name': 'TEST HOLDER',
                'date_of_birth': '1994-07-01',
                'expiry_date': '2034-09-02',
                'nationality': 'IND',
                'sex': 'F',
                'checks': [],
            },
        )
        nat_field = ExtractedField.objects.create(
            ocr_result=ocr,
            field_name='nationality',
            field_label='Nationality',
            extracted_value='HRA/INDIAN',
            extraction_status=FieldExtractionStatus.EXTRACTED,
        )
        results = validate_document_ocr(doc, user, ocr_result=ocr)
        nat_rule = next(r for r in results if r.rule_id == 'CROSS_FIELD_MRZ_NATIONALITY')
        self.assertEqual(nat_rule.validation_status, ValidationStatus.PASS)
        self.assertTrue(nat_rule.evidence['ocr_noise_warning'])
        self.assertEqual(nat_rule.evidence['normalized_visual'], 'INDIA')
        self.assertEqual(nat_rule.evidence['normalized_mrz'], 'INDIA')
        self.assertEqual(nat_rule.evidence['visual'], 'HRA/INDIAN')

        # Original OCR-extracted nationality MUST remain verbatim in DB
        nat_field.refresh_from_db()
        self.assertEqual(nat_field.extracted_value, 'HRA/INDIAN')
