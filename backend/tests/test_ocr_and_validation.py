"""Comprehensive tests for Phase 3 OCR, MRZ parsing, validation engine, analytics, and security."""

import io
import tempfile

import pymupdf
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image, ImageDraw, ImageFont
from rest_framework import status
from rest_framework.test import APITestCase

from apps.audit.models import AuditEventType, AuditLog
from apps.documents.models import Document, DocumentType
from apps.ocr.models import ClassificationStatus, ExtractedField, FieldExtractionStatus, OCRJob, OCRJobStatus, OCRResult
from apps.ocr.services.mrz import compute_mrz_check_digit, parse_mrz
from apps.validation.models import DocumentValidationResult, ValidationStatus

User = get_user_model()


def _load_font(size: int = 24):
    try:
        return ImageFont.truetype('arial.ttf', size)
    except OSError:
        return ImageFont.load_default()


def _render_text_image(lines: list[str], fmt: str = 'PNG', width: int = 1200, height: int = 800) -> bytes:
    img = Image.new('RGB', (width, height), (245, 248, 252))
    draw = ImageDraw.Draw(img)
    font = _load_font(26)
    y = 45
    for line in lines:
        draw.text((50, y), line, fill=(15, 25, 45), font=font)
        y += 52
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def _render_pdf(pages_lines: list[list[str]]) -> bytes:
    doc = pymupdf.open()
    for page_lines in pages_lines:
        page = doc.new_page(width=842, height=595)
        y = 60
        for line in page_lines:
            page.insert_text((50, y), line, fontsize=16)
            y += 32
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _valid_td3_mrz_lines(doc_num='A84937261', dob='900314', exp='301021', surname='CARTER', given='EMILY<ROSE'):
    l1 = f'P<UTO{surname}<<{given}'.ljust(44, '<')[:44]
    doc_f = doc_num.ljust(9, '<')[:9]
    doc_cd = compute_mrz_check_digit(doc_f)
    dob_cd = compute_mrz_check_digit(dob)
    exp_cd = compute_mrz_check_digit(exp)
    personal = '<' * 14
    personal_cd = '<'
    comp_input = doc_f + doc_cd + dob + dob_cd + exp + exp_cd + personal + personal_cd
    comp_cd = compute_mrz_check_digit(comp_input)
    l2 = f'{doc_f}{doc_cd}UTO{dob}{dob_cd}F{exp}{exp_cd}{personal}{personal_cd}{comp_cd}'
    return l1, l2


class Phase3OCRAndValidationTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()

        self.user_a = User.objects.create_user(
            email='ocr.officer.a@verishield.gov',
            full_name='OCR Officer A',
            password='StrongPassword#2026',
        )
        self.user_b = User.objects.create_user(
            email='ocr.officer.b@verishield.gov',
            full_name='OCR Officer B',
            password='StrongPassword#2026',
        )
        self.client.force_authenticate(user=self.user_a)

    def tearDown(self):
        self.override.disable()
        self.temp_dir.cleanup()

    def _upload_and_screen(self, filename: str, content: bytes, content_type: str, doc_type: str):
        f = SimpleUploadedFile(filename, content, content_type=content_type)
        up = self.client.post('/api/documents/upload/', {'document': f, 'document_type': doc_type}, format='multipart')
        self.assertEqual(up.status_code, status.HTTP_201_CREATED)
        doc_id = up.data['data']['document']['id']
        scr = self.client.post('/api/screenings/', {'document_id': doc_id}, format='json')
        self.assertEqual(scr.status_code, status.HTTP_201_CREATED)
        return doc_id

    def test_passport_png_ocr_mrz_validation_and_history(self):
        l1, l2 = _valid_td3_mrz_lines()
        img_bytes = _render_text_image(
            [
                'PASSPORT REPUBLIC OF UTOPIA',
                'Surname: CARTER',
                'Given Names: EMILY ROSE',
                'Passport No: A84937261',
                'Nationality: UTO',
                'Date of Birth: 14 MAR 1990',
                'Sex: F',
                'Date of Issue: 22 OCT 2020',
                'Date of Expiry: 21 OCT 2030',
                l1,
                l2,
            ],
            fmt='PNG',
        )
        doc_id = self._upload_and_screen('emily_passport.png', img_bytes, 'image/png', 'PASSPORT')

        # Run OCR
        ocr_res = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        self.assertEqual(ocr_res.status_code, status.HTTP_201_CREATED)
        result = ocr_res.data['data']['result']
        self.assertEqual(result['job']['status'], OCRJobStatus.COMPLETED)
        self.assertEqual(result['detected_document_type'], DocumentType.PASSPORT)
        self.assertTrue(result['mrz_detected'])
        self.assertTrue(result['mrz_data']['check_digits']['all_valid'])
        self.assertGreater(float(result['average_confidence']), 75.0)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.OCR_COMPLETED).exists())

        fields = {f['field_name']: f for f in result['fields']}
        self.assertEqual(fields['document_number']['extracted_value'], 'A84937261')
        self.assertEqual(fields['surname']['extracted_value'], 'CARTER')

        # Re-run OCR preserves version 1 history and creates version 2
        ocr_res_v2 = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        self.assertEqual(ocr_res_v2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ocr_res_v2.data['data']['job']['version'], 2)
        self.assertEqual(OCRJob.objects.filter(document_id=doc_id).count(), 2)

        # Manual field edit persists
        patch_res = self.client.patch(
            f'/api/ocr/documents/{doc_id}/fields/',
            {'fields': [{'field_name': 'issuing_country', 'extracted_value': 'UTO'}]},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertTrue(ExtractedField.objects.filter(field_name='issuing_country', is_manually_edited=True).exists())

        # Validate document
        val_res = self.client.post(f'/api/validation/documents/{doc_id}/validate/')
        self.assertEqual(val_res.status_code, status.HTTP_201_CREATED)
        rules = {r['rule_id']: r for r in val_res.data['data']['results']}
        self.assertEqual(rules['REQ_FIELDS_CHECK']['validation_status'], ValidationStatus.PASS)
        self.assertEqual(rules['DATE_EXPIRY_CHECK']['validation_status'], ValidationStatus.PASS)
        self.assertEqual(rules['MRZ_STRUCTURE_CHECK']['validation_status'], ValidationStatus.PASS)
        self.assertEqual(rules['CROSS_FIELD_MRZ_DOC_NUMBER']['validation_status'], ValidationStatus.PASS)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.DOCUMENT_VALIDATED).exists())

        # Dashboard & Reports real MySQL aggregations reflect this processed document
        dash_res = self.client.get('/api/analytics/dashboard/?range=7d')
        self.assertEqual(dash_res.status_code, status.HTTP_200_OK)
        self.assertEqual(dash_res.data['data']['summary']['total_documents'], 1)
        self.assertEqual(dash_res.data['data']['summary']['completed_screenings'], 1)

        rep_res = self.client.get('/api/analytics/reports/?range=30d')
        self.assertEqual(rep_res.status_code, status.HTTP_200_OK)
        self.assertEqual(rep_res.data['data']['summary']['total_documents'], 1)

    def test_driving_licence_jpeg_and_expired_date_validation(self):
        img_bytes = _render_text_image(
            [
                'DRIVING LICENCE',
                'Licence Number: DL99887766',
                'Full Name: ALEX MERCER',
                'Date of Birth: 10 MAY 1988',
                'Vehicle Categories: B, BE',
                'Issue Date: 01 JAN 2015',
                'Expiry Date: 01 JAN 2020',
                'Issuing Authority: DVLA',
            ],
            fmt='JPEG',
        )
        doc_id = self._upload_and_screen('alex_dl.jpg', img_bytes, 'image/jpeg', 'DRIVING_LICENSE')

        ocr_res = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        self.assertEqual(ocr_res.status_code, status.HTTP_201_CREATED)
        fields = {f['field_name']: f for f in ocr_res.data['data']['result']['fields']}
        self.assertEqual(fields['document_number']['extracted_value'], 'DL99887766')
        self.assertEqual(fields['vehicle_categories']['extracted_value'], 'B, BE')

        val_res = self.client.post(f'/api/validation/documents/{doc_id}/validate/')
        self.assertEqual(val_res.status_code, status.HTTP_201_CREATED)
        rules = {r['rule_id']: r for r in val_res.data['data']['results']}
        self.assertEqual(rules['DATE_EXPIRY_CHECK']['validation_status'], ValidationStatus.FAIL)
        self.assertEqual(rules['MRZ_STRUCTURE_CHECK']['validation_status'], ValidationStatus.NOT_APPLICABLE)

    def test_multipage_pdf_visa_and_national_id_extraction(self):
        visa_pdf = _render_pdf(
            [
                [
                    'ENTRY VISA',
                    'Visa Number: V44556677',
                    'Applicant Name: PRIYA SHARMA',
                    'Visa Category: B1/B2',
                    'Number of Entries: MULTIPLE',
                    'Issuing Country: USA',
                ],
                [
                    'Issue Date: 15 JAN 2024',
                    'Expiry Date: 14 JAN 2029',
                ],
            ]
        )
        visa_doc_id = self._upload_and_screen('visa_multipage.pdf', visa_pdf, 'application/pdf', 'VISA')
        ocr_visa = self.client.post(f'/api/ocr/documents/{visa_doc_id}/process/')
        self.assertEqual(ocr_visa.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ocr_visa.data['data']['job']['page_count'], 2)
        visa_fields = {f['field_name']: f for f in ocr_visa.data['data']['result']['fields']}
        self.assertEqual(visa_fields['document_number']['extracted_value'], 'V44556677')
        self.assertEqual(visa_fields['expiry_date']['source_page'], 2)

        nid_bytes = _render_text_image(
            [
                'NATIONAL IDENTITY CARD',
                'ID Number: NID123456',
                'Full Name: RAHMAN IDRIS',
                'Date of Birth: 14 MAR 1994',
                'Address: 12 JALAN MERDEKA',
                'Issuing Authority: JPN',
            ],
            fmt='PNG',
        )
        nid_doc_id = self._upload_and_screen('rahman_id.png', nid_bytes, 'image/png', 'NATIONAL_ID')
        ocr_nid = self.client.post(f'/api/ocr/documents/{nid_doc_id}/process/')
        self.assertEqual(ocr_nid.status_code, status.HTTP_201_CREATED)
        nid_fields = {f['field_name']: f for f in ocr_nid.data['data']['result']['fields']}
        self.assertEqual(nid_fields['document_number']['extracted_value'], 'NID123456')
        self.assertIn('12', nid_fields['address']['extracted_value'])
        self.assertIn('JALAN MERDEKA', nid_fields['address']['extracted_value'])
        self.assertEqual(nid_fields['issue_date']['extraction_status'], FieldExtractionStatus.NOT_DETECTED)

    def test_mrz_invalid_check_digit_malformed_and_cross_field_mismatch(self):
        l1, l2 = _valid_td3_mrz_lines(doc_num='A84937261')
        # Corrupt document check digit in MRZ line 2 (index 9)
        bad_digit = '9' if l2[9] != '9' else '8'
        bad_l2 = l2[:9] + bad_digit + l2[10:]
        parsed_bad = parse_mrz([{'text': l1, 'confidence': 95.0, 'page': 1}, {'text': bad_l2, 'confidence': 95.0, 'page': 1}])
        self.assertTrue(parsed_bad['detected'])
        self.assertFalse(parsed_bad['check_digits']['document_number_valid'])
        self.assertFalse(parsed_bad['check_digits']['all_valid'])

        parsed_malformed = parse_mrz(
            [
                {'text': 'P<UTOCARTER<<EMILY<<<<<<<<<<<<<<', 'confidence': 90.0, 'page': 1},
                {'text': 'INVALID_MRZ_LINE_WITHOUT_DATES<<<<<', 'confidence': 90.0, 'page': 1},
            ]
        )
        self.assertTrue(parsed_malformed['malformed'])

        # Cross-field mismatch: visual Passport No != MRZ Passport No
        mismatch_img = _render_text_image(
            [
                'PASSPORT REPUBLIC OF UTOPIA',
                'Surname: CARTER',
                'Given Names: EMILY ROSE',
                'Passport No: Z99999999',
                'Date of Birth: 14 MAR 1990',
                'Date of Expiry: 21 OCT 2030',
                l1,
                l2,
            ],
            fmt='PNG',
        )
        doc_id = self._upload_and_screen('mismatch.png', mismatch_img, 'image/png', 'PASSPORT')
        self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        val_res = self.client.post(f'/api/validation/documents/{doc_id}/validate/')
        rules = {r['rule_id']: r for r in val_res.data['data']['results']}
        self.assertEqual(rules['CROSS_FIELD_MRZ_DOC_NUMBER']['validation_status'], ValidationStatus.FAIL)

    def test_corrupted_pdf_fails_gracefully_and_sparse_doc_needs_review(self):
        # Create a PDF file that passes upload header check (%PDF-) but is corrupted internally
        bad_pdf = SimpleUploadedFile('corrupt.pdf', b'%PDF-1.4\nCORRUPT_BODY_DATA', content_type='application/pdf')
        up = self.client.post('/api/documents/upload/', {'document': bad_pdf, 'document_type': 'OTHER'}, format='multipart')
        self.assertEqual(up.status_code, status.HTTP_201_CREATED)
        doc_id = up.data['data']['document']['id']

        ocr_fail = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        self.assertEqual(ocr_fail.status_code, status.HTTP_422_UNPROCESSABLE_ENTITY)
        self.assertFalse(ocr_fail.data['success'])
        self.assertTrue(OCRJob.objects.filter(document_id=doc_id, status=OCRJobStatus.FAILED).exists())
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.OCR_FAILED).exists())

        # Blank/sparse image -> classification NEEDS_REVIEW and missing fields
        blank_img = _render_text_image([''], fmt='PNG')
        sparse_id = self._upload_and_screen('blank.png', blank_img, 'image/png', 'OTHER')
        ocr_sparse = self.client.post(f'/api/ocr/documents/{sparse_id}/process/')
        self.assertEqual(ocr_sparse.status_code, status.HTTP_201_CREATED)
        self.assertEqual(ocr_sparse.data['data']['result']['classification_status'], ClassificationStatus.NEEDS_REVIEW)

    def test_ocr_and_validation_security_and_ownership(self):
        img_bytes = _render_text_image(['PASSPORT', 'Surname: DOE'], fmt='PNG')
        doc_id = self._upload_and_screen('owned.png', img_bytes, 'image/png', 'PASSPORT')
        ocr_res = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        job_id = ocr_res.data['data']['job']['id']
        val_res = self.client.post(f'/api/validation/documents/{doc_id}/validate/')
        val_id = val_res.data['data']['results'][0]['id']

        # User B forbidden from all OCR & validation endpoints for User A's document
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.post(f'/api/ocr/documents/{doc_id}/process/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/ocr/documents/{doc_id}/results/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/ocr/jobs/{job_id}/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post(f'/api/validation/documents/{doc_id}/validate/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/validation/documents/{doc_id}/results/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/validation/results/{val_id}/').status_code, status.HTTP_403_FORBIDDEN)

        # Unauthenticated rejected with 401
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.post(f'/api/ocr/documents/{doc_id}/process/').status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.get('/api/analytics/dashboard/').status_code, status.HTTP_401_UNAUTHORIZED)
