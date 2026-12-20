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
from apps.ocr.services.extractor import extract_structured_fields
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
                    'Duration of Stay: 90 DAYS',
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
        self.assertEqual(visa_fields['stay_duration']['extracted_value'], '90 DAYS')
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

    def test_regression_date_of_issue_nationality_and_sex_extraction(self):
        # Sample reproducing real-world OCR layout issues:
        # "Dateof Issue" / "01/01/2015", standalone "INDIAN", "Sex/Sex" / "M"
        sample_lines = [
            {'text': 'REPUBLIC OF INDIA', 'confidence': 94.2, 'page': 1, 'bbox': [[40, 20], [320, 20], [320, 44], [40, 44]]},
            {'text': 'PASSPORT', 'confidence': 97.5, 'page': 1, 'bbox': [[40, 50], [180, 50], [180, 74], [40, 74]]},
            {'text': 'Passport No', 'confidence': 92.0, 'page': 1, 'bbox': [[40, 90], [180, 90], [180, 110], [40, 110]]},
            {'text': 'Z4189231', 'confidence': 96.4, 'page': 1, 'bbox': [[40, 115], [180, 115], [180, 138], [40, 138]]},
            {'text': 'Surname', 'confidence': 93.0, 'page': 1, 'bbox': [[40, 150], [150, 150], [150, 170], [40, 170]]},
            {'text': 'SHARMA', 'confidence': 96.1, 'page': 1, 'bbox': [[40, 175], [150, 175], [150, 198], [40, 198]]},
            {'text': 'Given Name(s)', 'confidence': 91.5, 'page': 1, 'bbox': [[40, 205], [190, 205], [190, 225], [40, 225]]},
            {'text': 'AARAV', 'confidence': 95.8, 'page': 1, 'bbox': [[40, 230], [140, 230], [140, 252], [40, 252]]},
            {'text': 'INDIAN', 'confidence': 95.0, 'page': 1, 'bbox': [[40, 270], [140, 270], [140, 294], [40, 294]]},
            {'text': 'Sex/Sex', 'confidence': 90.4, 'page': 1, 'bbox': [[260, 250], [340, 250], [340, 270], [260, 270]]},
            {'text': 'M', 'confidence': 93.7, 'page': 1, 'bbox': [[260, 274], [290, 274], [290, 296], [260, 296]]},
            {'text': 'Date of Birth', 'confidence': 92.5, 'page': 1, 'bbox': [[40, 310], [180, 310], [180, 330], [40, 330]]},
            {'text': '15/08/1992', 'confidence': 94.6, 'page': 1, 'bbox': [[40, 335], [160, 335], [160, 358], [40, 358]]},
            {'text': 'Dateof Issue', 'confidence': 89.2, 'page': 1, 'bbox': [[40, 370], [180, 370], [180, 390], [40, 390]]},
            {'text': '01/01/2015', 'confidence': 93.8, 'page': 1, 'bbox': [[40, 395], [160, 395], [160, 418], [40, 418]]},
            {'text': 'Date of Expiry', 'confidence': 92.1, 'page': 1, 'bbox': [[260, 370], [400, 370], [400, 390], [260, 390]]},
            {'text': '31/12/2029', 'confidence': 94.9, 'page': 1, 'bbox': [[260, 395], [380, 395], [380, 418], [260, 418]]},
        ]
        extracted = extract_structured_fields(DocumentType.PASSPORT, sample_lines, {})
        by_name = {f['field_name']: f for f in extracted}

        self.assertEqual(by_name['issue_date']['extracted_value'], '01/01/2015')
        self.assertEqual(by_name['issue_date']['extraction_status'], FieldExtractionStatus.EXTRACTED)
        # Confidence reflects exact line OCR confidence (93.8), never inflated
        self.assertAlmostEqual(by_name['issue_date']['confidence'], 93.8, places=1)

        self.assertEqual(by_name['nationality']['extracted_value'], 'INDIAN')
        self.assertEqual(by_name['nationality']['extraction_status'], FieldExtractionStatus.EXTRACTED)

        self.assertEqual(by_name['sex']['extracted_value'], 'Male')
        self.assertNotEqual(by_name['sex']['extracted_value'].lower(), 'sex')
        self.assertAlmostEqual(by_name['sex']['confidence'], 93.7, places=1)

        # Label variants for Date of Issue + Female Sex extraction
        for label in ('Date of Iss', 'Issue Date', 'Date Issued'):
            variant = extract_structured_fields(
                DocumentType.PASSPORT,
                [
                    {'text': label, 'confidence': 90.0, 'page': 1, 'bbox': [[10, 10], [120, 10], [120, 30], [10, 30]]},
                    {'text': '02/03/2020', 'confidence': 91.0, 'page': 1, 'bbox': [[10, 34], [120, 34], [120, 54], [10, 54]]},
                    {'text': 'Sex/Sexe: F', 'confidence': 92.0, 'page': 1, 'bbox': [[10, 70], [120, 70], [120, 90], [10, 90]]},
                ],
                {},
            )
            vmap = {f['field_name']: f for f in variant}
            self.assertEqual(vmap['issue_date']['extracted_value'], '02/03/2020')
            self.assertEqual(vmap['sex']['extracted_value'], 'Female')

        # Must NOT infer nationality solely from issuing country
        no_nat = extract_structured_fields(
            DocumentType.PASSPORT,
            [
                {'text': 'REPUBLIC OF INDIA', 'confidence': 95.0, 'page': 1},
                {'text': 'PASSPORT', 'confidence': 95.0, 'page': 1},
            ],
            {},
        )
        no_nat_map = {f['field_name']: f for f in no_nat}
        self.assertEqual(no_nat_map['nationality']['extraction_status'], FieldExtractionStatus.NOT_DETECTED)

    def test_regression_td3_mrz_checks_and_visual_cross_validation(self):
        doc_raw = 'Z4189231<'
        doc_cd = compute_mrz_check_digit(doc_raw)
        dob_raw = '920815'
        dob_cd = compute_mrz_check_digit(dob_raw)
        exp_raw = '291231'
        exp_cd = compute_mrz_check_digit(exp_raw)
        opt_raw = '<<<<<<<<<<<<<<'
        opt_cd = '<'
        comp_cd = compute_mrz_check_digit(f'{doc_raw}{doc_cd}{dob_raw}{dob_cd}{exp_raw}{exp_cd}{opt_raw}{opt_cd}')

        l1 = 'P<INDSHARMA<<AARAV<<<<<<<<<<<<<<<<<<<<<<<<<<'
        l2 = f'{doc_raw}{doc_cd}IND{dob_raw}{dob_cd}M{exp_raw}{exp_cd}{opt_raw}{opt_cd}{comp_cd}'
        self.assertEqual(len(l1), 44)
        self.assertEqual(len(l2), 44)

        parsed_valid = parse_mrz([{'text': l1, 'confidence': 95.0, 'page': 1}, {'text': l2, 'confidence': 95.0, 'page': 1}])
        self.assertTrue(parsed_valid['detected'])
        self.assertFalse(parsed_valid['malformed'])
        self.assertTrue(parsed_valid['valid'])
        checks_by_field = {c['field']: c for c in parsed_valid['checks']}
        self.assertEqual(checks_by_field['document_number']['status'], 'PASS')
        self.assertEqual(checks_by_field['date_of_birth']['status'], 'PASS')
        self.assertEqual(checks_by_field['expiry_date']['status'], 'PASS')
        self.assertEqual(checks_by_field['composite']['status'], 'PASS')

        # Tamper expiry check digit (position 27 in TD3 line 2)
        wrong_exp_cd = str((int(exp_cd) + 1) % 10)
        bad_exp_l2 = l2[:27] + wrong_exp_cd + l2[28:]
        parsed_bad_exp = parse_mrz([{'text': l1, 'confidence': 95.0, 'page': 1}, {'text': bad_exp_l2, 'confidence': 95.0, 'page': 1}])
        self.assertFalse(parsed_bad_exp['valid'])
        bad_checks = {c['field']: c for c in parsed_bad_exp['checks']}
        self.assertEqual(bad_checks['expiry_date']['status'], 'FAIL')
        self.assertEqual(bad_checks['expiry_date']['expected'], exp_cd)
        self.assertEqual(bad_checks['expiry_date']['actual'], wrong_exp_cd)
        self.assertEqual(bad_checks['composite']['status'], 'FAIL')

        # Truncated TD3 line 2 (<44 chars) must be flagged malformed
        parsed_short = parse_mrz([{'text': l1, 'confidence': 95.0, 'page': 1}, {'text': l2[:38], 'confidence': 95.0, 'page': 1}])
        self.assertTrue(parsed_short['malformed'])
        self.assertFalse(parsed_short['valid'])

        # Full end-to-end API pipeline with mismatches across all 6 visual vs MRZ fields
        mismatch_img = _render_text_image(
            [
                'PASSPORT REPUBLIC OF INDIA',
                'Passport No: X9999999',
                'Surname: PATEL',
                'Given Names: ROHAN',
                'Nationality: CANADIAN',
                'Sex/Sex: F',
                'Date of Birth: 01/01/1980',
                'Dateof Issue: 01/01/2015',
                'Date of Expiry: 10/10/2031',
                l1,
                l2,
            ],
            fmt='PNG',
        )
        doc_id = self._upload_and_screen('indian_mismatch.png', mismatch_img, 'image/png', 'PASSPORT')
        ocr_res = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        self.assertEqual(ocr_res.status_code, status.HTTP_201_CREATED)

        val_res = self.client.post(f'/api/validation/documents/{doc_id}/validate/')
        self.assertEqual(val_res.status_code, status.HTTP_201_CREATED)
        rules = {r['rule_id']: r for r in val_res.data['data']['results']}

        for cross_rule in (
            'CROSS_FIELD_MRZ_DOC_NUMBER',
            'CROSS_FIELD_MRZ_NAME',
            'CROSS_FIELD_MRZ_DOB',
            'CROSS_FIELD_MRZ_NATIONALITY',
            'CROSS_FIELD_MRZ_SEX',
            'CROSS_FIELD_MRZ_EXPIRY',
        ):
            self.assertIn(cross_rule, rules)
            self.assertEqual(rules[cross_rule]['validation_status'], ValidationStatus.FAIL, msg=f'{cross_rule} should report mismatch')
            self.assertNotIn('confirmed fraud', rules[cross_rule]['explanation'].lower())

        # Verify matching INDIAN <-> IND and Male <-> M cross-validation passes on another upload
        matching_img = _render_text_image(
            [
                'PASSPORT REPUBLIC OF INDIA',
                'Passport No: Z4189231',
                'Surname: SHARMA',
                'Given Names: AARAV',
                'Nationality: INDIAN',
                'Sex/Sex: M',
                'Date of Birth: 15/08/1992',
                'Dateof Issue: 01/01/2015',
                'Date of Expiry: 31/12/2029',
                l1,
                l2,
            ],
            fmt='PNG',
        )
        match_doc_id = self._upload_and_screen('indian_match.png', matching_img, 'image/png', 'PASSPORT')
        match_ocr = self.client.post(f'/api/ocr/documents/{match_doc_id}/process/')
        self.assertEqual(match_ocr.status_code, status.HTTP_201_CREATED)
        match_fields = {f['field_name']: f for f in match_ocr.data['data']['result']['fields']}
        self.assertEqual(match_fields['issue_date']['extracted_value'], '01/01/2015')
        self.assertEqual(match_fields['nationality']['extracted_value'], 'INDIAN')
        self.assertEqual(match_fields['sex']['extracted_value'], 'Male')

        match_val = self.client.post(f'/api/validation/documents/{match_doc_id}/validate/')
        self.assertEqual(match_val.status_code, status.HTTP_201_CREATED)
        match_rules = {r['rule_id']: r for r in match_val.data['data']['results']}
        self.assertEqual(match_rules['MRZ_STRUCTURE_CHECK']['validation_status'], ValidationStatus.PASS)
        self.assertEqual(match_rules['CROSS_FIELD_MRZ_NATIONALITY']['validation_status'], ValidationStatus.PASS)
        self.assertEqual(match_rules['CROSS_FIELD_MRZ_SEX']['validation_status'], ValidationStatus.PASS)

    def test_regression_indian_visa_classification_and_fields(self):
        # Synthetic bilingual Indian Visa mimicking noisy passport-labels & MRV-A MRZ
        img = Image.new('RGB', (1320, 760), color=(248, 250, 252))
        draw = ImageDraw.Draw(img)
        font = _load_font(26)
        small = _load_font(20)
        mrz_font = _load_font(22)

        draw.text((340, 40), 'REPUBLIC OF INDIA  VJ3492817', fill=(15, 23, 42), font=font)
        draw.text((120, 75), 'VISA', fill=(15, 23, 42), font=font)
        draw.text((120, 120), 'Last Name and Given Name', fill=(51, 65, 85), font=small)
        draw.text((120, 155), 'SHARMA AARAV', fill=(15, 23, 42), font=font)
        draw.text((120, 200), 'Passport No.', fill=(51, 65, 85), font=small)
        draw.text((510, 200), 'Visa Type', fill=(51, 65, 85), font=small)
        draw.text((800, 200), 'No of Entries', fill=(51, 65, 85), font=small)
        draw.text((120, 235), 'PQ', fill=(15, 23, 42), font=small)
        draw.text((510, 235), 'TOURIST', fill=(15, 23, 42), font=font)
        draw.text((800, 235), 'MULTIPLE', fill=(15, 23, 42), font=font)
        draw.text((120, 285), 'Date of Issue', fill=(51, 65, 85), font=small)
        draw.text((510, 285), 'Date of Expiry', fill=(51, 65, 85), font=small)
        draw.text((120, 320), '18/11/2023', fill=(15, 23, 42), font=font)
        draw.text((510, 320), '17-05-2024', fill=(15, 23, 42), font=font)
        draw.text((120, 410), 'Change of Passport Not Allowed', fill=(51, 65, 85), font=small)
        draw.text((100, 560), 'VTINDCHARMA<<AARAV<GARAVKUMAR<<<<<<<<<<<<<<<', fill=(15, 23, 42), font=mrz_font)
        draw.text((100, 610), 'Z8492014<<1IND8505246M1706262AUS<<<<<<<<<<<4', fill=(15, 23, 42), font=mrz_font)

        # Overlay red/blue ink stamp ellipses across the middle so OSD & DBNet stress is exercised
        draw.ellipse((350, 210, 620, 390), outline=(190, 60, 80), width=4)

        buf = io.BytesIO()
        img.save(buf, format='PNG')
        visa_bytes = buf.getvalue()

        # Upload even with PASSPORT declared type to test real classification override
        doc_id = self._upload_and_screen('stamped_indian_visa.png', visa_bytes, 'image/png', DocumentType.PASSPORT)
        ocr_res = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        self.assertEqual(ocr_res.status_code, status.HTTP_201_CREATED)
        result = ocr_res.data['data']['result']

        self.assertTrue(result['job']['engine_name'].startswith('RapidOCR'))
        self.assertEqual(result['detected_document_type'], DocumentType.VISA)
        self.assertEqual(result['classification_status'], ClassificationStatus.CLASSIFIED)
        self.assertGreaterEqual(float(result['average_confidence']), 85.0)

        fields = {f['field_name']: f for f in result['fields']}
        self.assertEqual(fields['document_number']['extracted_value'], 'VJ3492817')
        self.assertIn('SHARMA', fields['full_name']['extracted_value'].upper())
        self.assertEqual(fields['visa_category']['extracted_value'], 'TOURIST')
        self.assertEqual(fields['entries']['extracted_value'], 'MULTIPLE')
        self.assertEqual(fields['issue_date']['extracted_value'], '18/11/2023')
        self.assertEqual(fields['expiry_date']['extracted_value'], '17-05-2024')
        self.assertEqual(fields['issuing_country']['extracted_value'], 'INDIA')

    def test_regression_passport_fuzzy_labels_tilted_polygons_and_partial_mrz(self):
        # Reproduce real photographed Indian Passport layout: OCR typos ('Surmame', 'Dale of Exsiry',
        # 'Cemudality') + angled/tilted polygons + incomplete 1-line TD3 MRZ
        tilted_lines = [
            {'text': '0 / Passport No.', 'confidence': 86.58, 'page': 1, 'box': [[880, 185], [1046, 156], [1046, 178], [880, 207]]},
            {'text': 'Z8492014', 'confidence': 99.99, 'page': 1, 'box': [[885, 205], [1072, 180], [1072, 205], [885, 230]]},
            {'text': '2TTRG TURTU / REPUBLIC OF INDIA', 'confidence': 89.8, 'page': 1, 'box': [[384, 305], [833, 186], [833, 212], [384, 330]]},
            {'text': 'Code / Code', 'confidence': 94.91, 'page': 1, 'box': [[566, 291], [657, 292], [657, 310], [566, 309]]},
            {'text': 'IND', 'confidence': 99.99, 'page': 1, 'box': [[594, 307], [643, 323], [643, 340], [594, 324]]},
            {'text': 'q / Surmame', 'confidence': 76.26, 'page': 1, 'box': [[498, 371], [621, 359], [621, 380], [498, 392]]},
            {'text': 'KUMAR', 'confidence': 99.98, 'page': 1, 'box': [[506, 396], [600, 398], [600, 418], [506, 416]]},
            {'text': 'Sex / Sex', 'confidence': 96.99, 'page': 1, 'box': [[771, 408], [846, 413], [846, 430], [771, 425]]},
            {'text': 'M', 'confidence': 99.86, 'page': 1, 'box': [[801, 426], [827, 453], [827, 470], [801, 443]]},
            {'text': '/ Given Names', 'confidence': 91.83, 'page': 1, 'box': [[517, 429], [705, 394], [705, 418], [517, 452]]},
            {'text': 'AARAV G', 'confidence': 93.41, 'page': 1, 'box': [[527, 456], [649, 445], [649, 468], [527, 478]]},
            {'text': '/ Date of Birth', 'confidence': 93.05, 'page': 1, 'box': [[537, 489], [693, 464], [693, 485], [537, 510]]},
            {'text': '24/05/1985', 'confidence': 100.0, 'page': 1, 'box': [[546, 514], [713, 491], [713, 513], [546, 535]]},
            {'text': 'err of fef / Dale of Exsiry', 'confidence': 81.76, 'page': 1, 'box': [[955, 542], [1164, 504], [1164, 526], [955, 563]]},
            {'text': 'stet / Place of Birth', 'confidence': 86.62, 'page': 1, 'box': [[555, 548], [723, 520], [723, 542], [555, 569]]},
            {'text': '01/01/2025', 'confidence': 100.0, 'page': 1, 'box': [[985, 561], [1155, 537], [1155, 559], [985, 583]]},
            {'text': 'MUMBAI, MAHARASHTRA', 'confidence': 99.91, 'page': 1, 'box': [[564, 575], [876, 501], [876, 524], [564, 597]]},
            {'text': 'fe/ Date of Issue', 'confidence': 83.59, 'page': 1, 'box': [[595, 666], [813, 624], [813, 646], [595, 688]]},
            {'text': '01/01/2015', 'confidence': 100.0, 'page': 1, 'box': [[605, 692], [776, 668], [776, 690], [605, 714]]},
            {'text': 'R/INDIAN', 'confidence': 93.86, 'page': 1, 'box': [[696, 270], [855, 249], [855, 272], [696, 293]]},
            {'text': 'Z8492014<1IND8505246M2501014<<<<<<<<<<<<<<<<4', 'confidence': 99.85, 'page': 1, 'box': [[356, 919], [1237, 655], [1237, 682], [356, 945]]},
        ]
        partial_mrz = parse_mrz(tilted_lines)
        self.assertTrue(partial_mrz['detected'])
        self.assertTrue(partial_mrz['incomplete'])
        self.assertFalse(partial_mrz['valid'])  # Never mark incomplete MRZ as valid
        self.assertEqual(partial_mrz['format'], 'TD3_PARTIAL')
        self.assertEqual(partial_mrz['document_number'], 'Z8492014')
        self.assertEqual(partial_mrz['date_of_birth'], '1985-05-24')
        self.assertEqual(partial_mrz['expiry_date'], '2025-01-01')

        ext = extract_structured_fields(DocumentType.PASSPORT, tilted_lines, partial_mrz, 'en')
        by_key = {f['field_name']: f for f in ext}
        self.assertEqual(by_key['surname']['extracted_value'], 'KUMAR')
        self.assertEqual(by_key['given_names']['extracted_value'], 'AARAV G')
        self.assertEqual(by_key['full_name']['extracted_value'], 'AARAV G KUMAR')
        self.assertEqual(by_key['document_number']['extracted_value'], 'Z8492014')
        self.assertEqual(by_key['nationality']['extracted_value'], 'INDIAN')
        self.assertEqual(by_key['date_of_birth']['extracted_value'], '24/05/1985')
        self.assertEqual(by_key['place_of_birth']['extracted_value'], 'MUMBAI, MAHARASHTRA')
        self.assertEqual(by_key['sex']['extracted_value'], 'Male')
        self.assertEqual(by_key['issue_date']['extracted_value'], '01/01/2015')
        self.assertEqual(by_key['expiry_date']['extracted_value'], '01/01/2025')
        self.assertEqual(by_key['issuing_country']['extracted_value'], 'IND')

        # Test OCR confusion normalization (O->0 in numeric DOB position) while preserving raw line
        doc_raw = 'Z8492014<'
        doc_cd = compute_mrz_check_digit(doc_raw)
        dob_clean = '850524'
        dob_cd = compute_mrz_check_digit(dob_clean)
        exp_clean = '250101'
        exp_cd = compute_mrz_check_digit(exp_clean)
        opt_part = '<<<<<<<<<<<<<<'
        opt_cd = '<'
        comp_cd = compute_mrz_check_digit(f'{doc_raw}{doc_cd}{dob_clean}{dob_cd}{exp_clean}{exp_cd}{opt_part}{opt_cd}')
        raw_l1 = 'P<INDKUMAR<<AARAV<G<<<<<<<<<<<<<<<<<<<<<<<<<'
        raw_l2 = f'{doc_raw}{doc_cd}IND85O524{dob_cd}M{exp_clean}{exp_cd}{opt_part}{opt_cd}{comp_cd}'  # 'O' instead of '0' in DOB
        self.assertEqual(len(raw_l2), 44)
        norm_mrz = parse_mrz([{'text': raw_l1, 'confidence': 95.0, 'page': 1}, {'text': raw_l2, 'confidence': 95.0, 'page': 1}])
        self.assertTrue(norm_mrz['detected'])
        self.assertTrue(norm_mrz['ocr_normalized'])
        self.assertEqual(norm_mrz['raw_lines'][1], raw_l2)  # Raw untouched
        self.assertEqual(norm_mrz['date_of_birth'], '1985-05-24')  # Normalized parsed
        self.assertTrue(norm_mrz['valid'])

    def test_regression_indian_driving_licence_all_fields_and_classification(self):
        from apps.ocr.services.classifier import classify_document_with_profile
        dl_lines = [
            {'text': 'THE UNION OF INDIA', 'confidence': 97.67, 'page': 1},
            {'text': 'MAHARASHTRA STATE MOTOR DRIVING LICENCE', 'confidence': 99.37, 'page': 1},
            {'text': 'DOI : 24-01-2007', 'confidence': 96.66, 'page': 1},
            {'text': 'DL No: MH03 20080022135', 'confidence': 99.27, 'page': 1},
            {'text': 'Valid Till : 23-01-2027 (NT)', 'confidence': 98.21, 'page': 1},
            {'text': 'COV', 'confidence': 68.21, 'page': 1},
            {'text': 'MCWG', 'confidence': 99.99, 'page': 1},
            {'text': 'LMV', 'confidence': 99.96, 'page': 1},
            {'text': 'TRANS', 'confidence': 99.98, 'page': 1},
            {'text': 'DOB : 01-12-1987', 'confidence': 99.35, 'page': 1},
            {'text': 'Name : BABU KHAN', 'confidence': 90.97, 'page': 1},
            {'text': 'Add: KAMLA RAMAN NAGAR, BAIGANWADI,', 'confidence': 98.97, 'page': 1},
            {'text': 'GOVANDI, MUMBAI.', 'confidence': 99.82, 'page': 1},
            {'text': 'OBEUFDRIN', 'confidence': 85.14, 'page': 1},
            {'text': 'PIN: 400043', 'confidence': 97.5, 'page': 1},
            {'text': 'Issuing Authority:MH03 2008261', 'confidence': 99.16, 'page': 1},
        ]
        raw_text = '\n'.join(ln['text'] for ln in dl_lines)
        det, _, conf, st = classify_document_with_profile(raw_text, {'detected': False}, declared_type=DocumentType.DRIVING_LICENSE)
        self.assertEqual(det, DocumentType.DRIVING_LICENSE)
        self.assertEqual(st, ClassificationStatus.CLASSIFIED)
        self.assertGreaterEqual(conf, 75.0)

        ext = extract_structured_fields(det, dl_lines, {'detected': False}, 'en')
        by_key = {f['field_name']: f['extracted_value'] for f in ext}
        self.assertEqual(by_key['document_number'], 'MH03 20080022135')
        self.assertEqual(by_key['full_name'], 'BABU KHAN')
        self.assertEqual(by_key['date_of_birth'], '01-12-1987')
        self.assertEqual(by_key['issue_date'], '24-01-2007')
        self.assertEqual(by_key['expiry_date'], '23-01-2027')
        self.assertEqual(by_key['vehicle_categories'], 'MCWG, LMV, TRANS')
        self.assertEqual(by_key['issuing_authority'], 'MH03 2008261')
        self.assertEqual(by_key['address'], 'KAMLA RAMAN NAGAR, BAIGANWADI, GOVANDI, MUMBAI., PIN: 400043')

    def test_regression_damaged_passport_given_names_and_full_name_composition(self):
        """Exact damage_passport.pdf OCR line geometry: '/Given Name(s)' must map to the line below, never '(s)'."""
        from apps.ocr.services.extractor import extract_structured_fields
        from apps.ocr.services.mrz import parse_mrz

        lines = [
            {'text': 'HRGTUTTGU IREPUBLIC OF INDIA', 'confidence': 91.0, 'page': 1, 'box': [[686, 139], [1661, 143], [1661, 204], [686, 200]]},
            {'text': 'SP003369', 'confidence': 99.95, 'page': 1, 'box': [[1751, 308], [2172, 304], [2172, 354], [1751, 359]]},
            {'text': '34/Surname', 'confidence': 92.0, 'page': 1, 'box': [[859, 399], [1108, 402], [1108, 437], [859, 434]]},
            {'text': 'THAPLIYAL', 'confidence': 99.99, 'page': 1, 'box': [[858, 446], [1134, 448], [1134, 495], [858, 493]]},
            {'text': '/Given Name(s)', 'confidence': 93.0, 'page': 1, 'box': [[858, 507], [1270, 511], [1270, 550], [858, 545]]},
            {'text': 'GARIMA', 'confidence': 99.98, 'page': 1, 'box': [[859, 560], [1059, 560], [1059, 607], [859, 607]]},
            {'text': 'fo/Sex', 'confidence': 88.0, 'page': 1, 'box': [[1392, 616], [1533, 619], [1532, 664], [1391, 661]]},
            {'text': '/ Date of Birth', 'confidence': 91.0, 'page': 1, 'box': [[859, 618], [1184, 622], [1184, 661], [859, 657]]},
            {'text': 'F', 'confidence': 99.0, 'page': 1, 'box': [[1437, 669], [1476, 669], [1476, 718], [1437, 718]]},
            {'text': '01/07/1994', 'confidence': 99.99, 'page': 1, 'box': [[859, 673], [1122, 673], [1122, 717], [859, 717]]},
            {'text': 'P<INDTHAPLIYAL<<GARIMA<<<<<<<<<<<<<<<<<<<<<<', 'confidence': 96.0, 'page': 1, 'box': [[192, 1283], [2123, 1285], [2123, 1336], [192, 1333]]},
            {'text': 'SP0033692IND9407015F34090281065269546124<78', 'confidence': 95.0, 'page': 1, 'box': [[191, 1388], [2120, 1391], [2120, 1445], [191, 1442]]},
        ]
        mrz = parse_mrz(lines)
        self.assertTrue(mrz['detected'])
        self.assertTrue(mrz['malformed'])
        self.assertFalse(mrz['valid'])
        self.assertEqual(mrz['surname'], 'THAPLIYAL')
        self.assertEqual(mrz['given_names'], 'GARIMA')

        ext = extract_structured_fields(DocumentType.PASSPORT, lines, mrz, 'en')
        by_key = {f['field_name']: f for f in ext}
        self.assertEqual(by_key['surname']['extracted_value'], 'THAPLIYAL')
        self.assertEqual(by_key['given_names']['extracted_value'], 'GARIMA')
        self.assertEqual(by_key['given_names']['source'], 'visual')
        self.assertEqual(by_key['full_name']['extracted_value'], 'GARIMA THAPLIYAL')
        self.assertEqual(by_key['full_name']['source'], 'composed_visual')
        self.assertEqual(by_key['sex']['extracted_value'], 'Female')

    def test_regression_passport_given_name_variations_and_mrz_disagreement(self):
        from apps.ocr.services.extractor import extract_structured_fields
        from apps.ocr.models import FieldExtractionStatus

        # 1) Bilingual English/French + multiple given names + tilted polygon
        bi_lines = [
            {'text': 'Surname / Nom', 'confidence': 95.0, 'page': 1, 'box': [[100, 100], [320, 110], [320, 135], [100, 125]]},
            {'text': 'SHARMA', 'confidence': 98.0, 'page': 1, 'box': [[100, 142], [260, 152], [260, 178], [100, 168]]},
            {'text': 'Given Name(s) / Prénom', 'confidence': 94.0, 'page': 1, 'box': [[100, 190], [420, 200], [420, 226], [100, 216]]},
            {'text': 'ARJUN VIKRAM', 'confidence': 97.5, 'page': 1, 'box': [[100, 232], [350, 242], [350, 268], [100, 258]]},
        ]
        res_bi = {f['field_name']: f for f in extract_structured_fields(DocumentType.PASSPORT, bi_lines, {'detected': False}, 'en')}
        self.assertEqual(res_bi['given_names']['extracted_value'], 'ARJUN VIKRAM')
        self.assertEqual(res_bi['surname']['extracted_value'], 'SHARMA')
        self.assertEqual(res_bi['full_name']['extracted_value'], 'ARJUN VIKRAM SHARMA')

        # 2) OCR typo variations ('Giv en Names', 'Given Narnes') + Hindi bilingual label
        for label in ('Giv en Names', 'Given Narnes', 'दिया गया नाम / Given Name(s)'):
            typo_lines = [
                {'text': 'Surname', 'confidence': 95.0, 'page': 1, 'box': [[50, 50], [200, 50], [200, 75], [50, 75]]},
                {'text': 'VERMA', 'confidence': 98.0, 'page': 1, 'box': [[50, 82], [180, 82], [180, 110], [50, 110]]},
                {'text': label, 'confidence': 92.0, 'page': 1, 'box': [[50, 120], [320, 120], [320, 145], [50, 145]]},
                {'text': 'NEHA', 'confidence': 97.0, 'page': 1, 'box': [[50, 152], [170, 152], [170, 180], [50, 180]]},
            ]
            out = {f['field_name']: f for f in extract_structured_fields(DocumentType.PASSPORT, typo_lines, {'detected': False}, 'en')}
            self.assertEqual(out['given_names']['extracted_value'], 'NEHA', f'Failed for label: {label}')
            self.assertEqual(out['full_name']['extracted_value'], 'NEHA VERMA', f'Failed full_name for label: {label}')

        # 3) Partially obscured Given Names (no visual value, no MRZ) must stay NOT_DETECTED (never fabricated)
        obscured_lines = [
            {'text': 'Surname', 'confidence': 95.0, 'page': 1, 'box': [[50, 50], [200, 50], [200, 75], [50, 75]]},
            {'text': 'PATEL', 'confidence': 96.0, 'page': 1, 'box': [[50, 82], [180, 82], [180, 110], [50, 110]]},
            {'text': '/Given Name(s)', 'confidence': 90.0, 'page': 1, 'box': [[50, 120], [260, 120], [260, 145], [50, 145]]},
            {'text': '##', 'confidence': 35.0, 'page': 1, 'box': [[50, 152], [100, 152], [100, 175], [50, 175]]},
        ]
        out_obs = {f['field_name']: f for f in extract_structured_fields(DocumentType.PASSPORT, obscured_lines, {'detected': False}, 'en')}
        self.assertEqual(out_obs['given_names']['extraction_status'], FieldExtractionStatus.NOT_DETECTED)
        self.assertEqual(out_obs['given_names']['extracted_value'], '')
        self.assertEqual(out_obs['surname']['extracted_value'], 'PATEL')

        # 4) Visual vs MRZ disagreement must flag REQUIRES_REVIEW without silently overwriting visual value
        disagree_mrz = {
            'detected': True,
            'surname': 'KUMAR',
            'given_names': 'ROHAN',
            'full_name': 'ROHAN KUMAR',
            'confidence': 97.0,
            'page': 1,
        }
        disagree_lines = [
            {'text': 'Surname', 'confidence': 95.0, 'page': 1, 'box': [[50, 50], [200, 50], [200, 75], [50, 75]]},
            {'text': 'KUMAR', 'confidence': 98.0, 'page': 1, 'box': [[50, 82], [180, 82], [180, 110], [50, 110]]},
            {'text': '/Given Name(s)', 'confidence': 95.0, 'page': 1, 'box': [[50, 120], [260, 120], [260, 145], [50, 145]]},
            {'text': 'ROHIT', 'confidence': 98.0, 'page': 1, 'box': [[50, 152], [180, 152], [180, 180], [50, 180]]},
        ]
        out_dis = {f['field_name']: f for f in extract_structured_fields(DocumentType.PASSPORT, disagree_lines, disagree_mrz, 'en')}
        self.assertEqual(out_dis['given_names']['extracted_value'], 'ROHIT')
        self.assertEqual(out_dis['given_names']['source'], 'visual_mrz_mismatch')
        self.assertEqual(out_dis['given_names']['extraction_status'], FieldExtractionStatus.REQUIRES_REVIEW)
        self.assertEqual(out_dis['full_name']['extraction_status'], FieldExtractionStatus.REQUIRES_REVIEW)

    def test_visa_stay_duration_extraction_variations(self):
        from apps.ocr.services.extractor import extract_structured_fields

        # 1) Label above numeric value (e.g. 'Duration of Stay' -> '90')
        below_num = [
            {'text': 'VISA', 'confidence': 98.0, 'page': 1, 'box': [[50, 20], [150, 20], [150, 45], [50, 45]]},
            {'text': 'Duration of Stay', 'confidence': 94.0, 'page': 1, 'box': [[50, 60], [260, 60], [260, 85], [50, 85]]},
            {'text': '90', 'confidence': 97.0, 'page': 1, 'box': [[50, 92], [110, 92], [110, 118], [50, 118]]},
        ]
        out_num = {f['field_name']: f for f in extract_structured_fields(DocumentType.VISA, below_num, {'detected': False}, 'en')}
        self.assertEqual(out_num['stay_duration']['extracted_value'], '90')
        self.assertEqual(out_num['stay_duration']['normalized_value'], '90 DAYS')
        self.assertEqual(out_num['stay_duration']['extraction_status'], FieldExtractionStatus.EXTRACTED)

        # 2) Standalone phrase without label ('UP TO 30 DAYS', '6 MONTHS')
        for phrase in ('UP TO 30 DAYS', '6 MONTHS'):
            standalone_lines = [
                {'text': 'ENTRY VISA', 'confidence': 97.0, 'page': 1, 'box': [[50, 20], [200, 20], [200, 45], [50, 45]]},
                {'text': phrase, 'confidence': 95.0, 'page': 1, 'box': [[50, 80], [280, 80], [280, 108], [50, 108]]},
            ]
            out_st = {f['field_name']: f for f in extract_structured_fields(DocumentType.VISA, standalone_lines, {'detected': False}, 'en')}
            self.assertEqual(out_st['stay_duration']['extracted_value'], phrase)
            self.assertEqual(out_st['stay_duration']['extraction_status'], FieldExtractionStatus.EXTRACTED)

        # 3) Bilingual / inline label + value
        inline_lines = [
            {'text': 'Stay Duration: 180 Days', 'confidence': 96.0, 'page': 1, 'box': [[50, 40], [320, 40], [320, 68], [50, 68]]},
        ]
        out_in = {f['field_name']: f for f in extract_structured_fields(DocumentType.VISA, inline_lines, {'detected': False}, 'en')}
        self.assertEqual(out_in['stay_duration']['extracted_value'], '180 Days')
        self.assertEqual(out_in['stay_duration']['normalized_value'], '180 DAYS')

        # 4) Missing value / label-only must stay NOT_DETECTED (never return label or fabricate)
        missing_lines = [
            {'text': 'ENTRY VISA', 'confidence': 96.0, 'page': 1, 'box': [[50, 20], [200, 20], [200, 45], [50, 45]]},
            {'text': 'Duration of Stay', 'confidence': 95.0, 'page': 1, 'box': [[50, 60], [260, 60], [260, 85], [50, 85]]},
        ]
        out_miss = {f['field_name']: f for f in extract_structured_fields(DocumentType.VISA, missing_lines, {'detected': False}, 'en')}
        self.assertEqual(out_miss['stay_duration']['extraction_status'], FieldExtractionStatus.NOT_DETECTED)
        self.assertEqual(out_miss['stay_duration']['extracted_value'], '')
