"""Dedicated Aadhaar bilingual OCR, classification, privacy masking, and non-MRZ validation tests."""

import tempfile
import unicodedata

import cv2
import numpy as np
import pymupdf
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.documents.models import Document, DocumentType
from apps.ocr.models import ClassificationStatus, ExtractedField, OCRJob, OCRResult
from apps.ocr.services.classifier import classify_document_with_profile
from apps.ocr.services.extractor import extract_structured_fields

User = get_user_model()


def _levenshtein(a, b) -> int:
    if len(a) < len(b):
        return _levenshtein(b, a)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a):
        curr = [i + 1]
        for j, cb in enumerate(b):
            curr.append(min(prev[j + 1] + 1, curr[j] + 1, prev[j] + (0 if ca == cb else 1)))
        prev = curr
    return prev[-1]


def _cer_wer(ground_truth: str, ocr_text: str) -> tuple[float, float]:
    ref = unicodedata.normalize('NFC', ' '.join(ground_truth.split()))
    hyp = unicodedata.normalize('NFC', ' '.join(ocr_text.split()))
    cer = (_levenshtein(list(ref), list(hyp)) / max(1, len(ref))) * 100.0
    rw = ref.split()
    hw = hyp.split()
    wer = (_levenshtein(rw, hw) / max(1, len(rw))) * 100.0
    return round(cer, 2), round(wer, 2)


def _render_synthetic_aadhaar_jpeg() -> tuple[bytes, str]:
    doc = pymupdf.open()
    page = doc.new_page(width=900, height=580)
    page.draw_rect(pymupdf.Rect(20, 20, 880, 560), color=(0.75, 0.78, 0.82), fill=(0.97, 0.98, 0.99), width=2)
    page.draw_rect(pymupdf.Rect(40, 35, 860, 62), fill=(0.98, 0.60, 0.25))
    page.draw_rect(pymupdf.Rect(40, 65, 860, 92), fill=(0.15, 0.58, 0.25))
    page.draw_rect(pymupdf.Rect(55, 130, 235, 340), color=(0.5, 0.5, 0.5), fill=(0.86, 0.88, 0.91))
    page.draw_rect(pymupdf.Rect(685, 135, 845, 295), color=(0.2, 0.2, 0.2), fill=(0.92, 0.92, 0.92))

    html = """
    <div style="font-family: Arial, Nirmala UI, Segoe UI, sans-serif; color: #111827;">
      <div style="text-align: center; font-size: 18px; font-weight: bold; margin-bottom: 12px;">
        भारत सरकार &nbsp;&nbsp; GOVERNMENT OF INDIA
      </div>
      <div style="margin-left: 205px; margin-right: 175px; font-size: 18px; line-height: 1.55;">
        <div>राहुल कुमार शर्मा</div>
        <div style="font-weight: 600;">Rahul Kumar Sharma</div>
        <div>जन्म तिथि / DOB: 15/08/1992</div>
        <div>पुरुष / MALE</div>
        <div style="margin-top: 8px; font-size: 14px;">
          पता: 42 गांधी नगर, नई दिल्ली - 110001<br>
          Address: 42 Gandhi Nagar, New Delhi - 110001
        </div>
      </div>
      <div style="text-align: center; font-size: 24px; font-weight: bold; margin-top: 28px; letter-spacing: 2px;">
        4582 9103 7462
      </div>
      <div style="text-align: center; font-size: 14px; margin-top: 6px; color: #374151;">
        मेरा आधार, मेरी पहचान &nbsp;|&nbsp; Unique Identification Authority of India
      </div>
    </div>
    """
    page.insert_htmlbox(pymupdf.Rect(45, 100, 855, 535), html)
    pix = page.get_pixmap(dpi=150)
    raw = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    bgr = cv2.cvtColor(raw, cv2.COLOR_RGBA2BGR if pix.n == 4 else cv2.COLOR_RGB2BGR)
    noise = np.random.default_rng(42).normal(0, 3.0, bgr.shape).astype(np.int16)
    noisy = np.clip(bgr.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    ok, enc = cv2.imencode('.jpg', noisy, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
    assert ok
    doc.close()

    # Ground truth uses masked Aadhaar digits since raw_text masks first 8 digits for privacy
    gt_masked = (
        'भारत सरकार GOVERNMENT OF INDIA राहुल कुमार शर्मा Rahul Kumar Sharma '
        'जन्म तिथि / DOB: 15/08/1992 पुरुष / MALE पता: 42 गांधी नगर, नई दिल्ली - 110001 '
        'Address: 42 Gandhi Nagar, New Delhi - 110001 XXXX XXXX 7462 '
        'मेरा आधार, मेरी पहचान | Unique Identification Authority of India'
    )
    return enc.tobytes(), gt_masked


class AadhaarRegressionTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()

        self.user = User.objects.create_user(
            email='aadhaar.officer@verishield.gov',
            full_name='Aadhaar Officer',
            password='StrongPassword#2026',
        )
        self.client.force_authenticate(user=self.user)

    def tearDown(self):
        self.override.disable()
        self.temp_dir.cleanup()

    def test_synthetic_aadhaar_bilingual_ocr_classification_masking_and_non_mrz(self):
        jpg_bytes, gt_masked = _render_synthetic_aadhaar_jpeg()
        # Simulate user uploading while 'PASSPORT' was default in Step 1
        f = SimpleUploadedFile('aadhaar_sample.jpg', jpg_bytes, content_type='image/jpeg')
        up = self.client.post('/api/documents/upload/', {'document': f, 'document_type': 'PASSPORT'}, format='multipart')
        self.assertEqual(up.status_code, status.HTTP_201_CREATED)
        doc_id = up.data['data']['document']['id']
        self.client.post('/api/screenings/', {'document_id': doc_id}, format='json')

        ocr_res = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        self.assertEqual(ocr_res.status_code, status.HTTP_201_CREATED)
        res = ocr_res.data['data']['result']
        job = ocr_res.data['data']['job']

        # 1. Classification: classified as AADHAAR (not PASSPORT)
        self.assertEqual(res['detected_document_type'], DocumentType.AADHAAR)
        self.assertEqual(res['document_subtype'], 'AADHAAR')
        self.assertEqual(res['classification_status'], ClassificationStatus.CLASSIFIED)
        self.assertFalse(res['mrz_detected'])

        # 2. Mixed Hindi + English language & script detection
        self.assertEqual(res['detected_languages'], ['Hindi', 'English'])
        self.assertEqual(res['detected_scripts'], ['DEVANAGARI', 'LATIN'])
        self.assertTrue(res['is_mixed_language'])
        self.assertEqual(res['detected_language'], 'hi')
        self.assertEqual(res['detected_language_name'], 'Hindi')

        # 3. Accuracy & engine verification (Tesseract eng+hin vs poor legacy English)
        self.assertIn('Tesseract', job['engine_name'])
        self.assertIn('eng+hin', job['model_version'])
        cer, wer = _cer_wer(gt_masked, res['raw_text'])
        self.assertLessEqual(cer, 5.0)
        self.assertLessEqual(wer, 10.0)
        self.assertGreater(float(res['average_confidence']), 80.0)
        self.assertIsNotNone(res['field_extraction_confidence'])

        # 4. Aadhaar-specific fields ONLY (no Passport/MRZ/Expiry fields)
        fields = {f['field_name']: f for f in res['fields']}
        self.assertEqual(set(fields.keys()), {'full_name', 'date_of_birth', 'gender', 'address', 'document_number', 'document_type_label'})
        for forbidden in ('surname', 'given_names', 'expiry_date', 'nationality', 'mrz_line_1', 'mrz_line_2', 'sex'):
            self.assertNotIn(forbidden, fields)

        # Hindi + English name preservation & transliteration separated
        self.assertIn('राहुल', fields['full_name']['extracted_value'])
        self.assertIn('Rahul', fields['full_name']['normalized_value'])
        self.assertTrue(fields['full_name']['transliterated_value'])

        # DOB, Gender, Address
        self.assertEqual(fields['date_of_birth']['extracted_value'], '15/08/1992')
        self.assertIn('MALE', fields['gender']['extracted_value'].upper())
        self.assertEqual(fields['gender']['normalized_value'], 'Male')
        self.assertIn('110001', fields['address']['extracted_value'])
        self.assertEqual(fields['document_type_label']['extracted_value'], 'Aadhaar Card')

        # 5. Sensitive identifier masking across API response, raw text, DB Document, and DB OCRResult
        self.assertEqual(fields['document_number']['extracted_value'], 'XXXX XXXX 7462')
        self.assertNotIn('4582 9103', res['raw_text'])
        self.assertNotIn('45829103', res['raw_text'])
        self.assertEqual(Document.objects.get(pk=doc_id).document_number, 'XXXX XXXX 7462')
        self.assertNotIn('4582 9103', OCRResult.objects.get(document_id=doc_id).raw_text)
        self.assertTrue(ExtractedField.objects.filter(ocr_result_id=res['id'], field_confidence__isnull=False).exists())
        self.assertTrue(OCRJob.objects.filter(document_id=doc_id, status='COMPLETED').exists())

        # 6. Validation: ZERO Passport MRZ rules run on Aadhaar documents
        val_res = self.client.post(f'/api/validation/documents/{doc_id}/validate/')
        self.assertEqual(val_res.status_code, status.HTTP_201_CREATED)
        rules = {r['rule_id']: r for r in val_res.data['data']['results']}
        self.assertNotIn('MRZ_STRUCTURE_CHECK', rules)
        for rule_id in rules:
            self.assertFalse(rule_id.startswith('CROSS_FIELD_MRZ_'))
        self.assertEqual(rules['REQ_FIELDS_CHECK']['validation_status'], 'PASS')
        self.assertEqual(rules['DOC_NUMBER_FORMAT']['validation_status'], 'PASS')

    def test_non_aadhaar_indian_id_not_classified_as_aadhaar(self):
        # Voter ID must NOT become Aadhaar
        voter_type, _, _, _ = classify_document_with_profile(
            'ELECTION COMMISSION OF INDIA\nELECTOR PHOTO IDENTITY CARD\nName: RAVI PATEL',
            {},
            DocumentType.NATIONAL_ID,
        )
        self.assertEqual(voter_type, DocumentType.NATIONAL_ID)

        # Indian Passport with P<IND MRZ must classify as PASSPORT, never Aadhaar
        pass_type, _, _, pass_status = classify_document_with_profile(
            'PASSPORT REPUBLIC OF INDIA\nP<INDPATEL<<RAVI',
            {'detected': True, 'malformed': False, 'format': 'TD3'},
            DocumentType.PASSPORT,
        )
        self.assertEqual(pass_type, DocumentType.PASSPORT)
        self.assertEqual(pass_status, ClassificationStatus.CLASSIFIED)

        # Generic ambiguous text returns NEEDS_REVIEW instead of guessing AADHAAR
        amb_type, _, _, amb_status = classify_document_with_profile(
            'GOVERNMENT OF INDIA\nOFFICE MEMORANDUM',
            {},
            DocumentType.OTHER,
        )
        self.assertNotEqual(amb_type, DocumentType.AADHAAR)
        self.assertEqual(amb_status, ClassificationStatus.NEEDS_REVIEW)

    def test_screenshot_sparse_aadhaar_and_tricolor_number_recovery(self):
        # 1) Exact sparse 6-line raw OCR text observed in screenshot must still classify as AADHAAR & extract Name/DOB/Gender
        sparse_raw = '\n'.join([
            'sf TN',
            'AADHAAR',
            'सुनील राजेंद्र यादव',
            'Sunil Rajendra Yadav',
            '~ oH तारीख / DOB: 21/06/1999',
            'पुरुष / Male',
        ])
        det_type, subtype, conf, cls_status = classify_document_with_profile(sparse_raw, {}, DocumentType.PASSPORT)
        self.assertEqual(det_type, DocumentType.AADHAAR)
        self.assertEqual(subtype, 'AADHAAR')
        self.assertEqual(cls_status, ClassificationStatus.CLASSIFIED)
        self.assertGreaterEqual(conf, 75.0)

        sparse_lines = [
            {'text': ln, 'confidence': 76.9, 'page': 1}
            for ln in sparse_raw.splitlines()
        ]
        flds = {f['field_name']: f for f in extract_structured_fields('AADHAAR', sparse_lines, {}, 'hi')}
        self.assertEqual(flds['full_name']['extracted_value'], 'सुनील राजेंद्र यादव')
        self.assertEqual(flds['full_name']['normalized_value'], 'Sunil Rajendra Yadav')
        self.assertEqual(flds['date_of_birth']['extracted_value'], '21/06/1999')
        self.assertEqual(flds['gender']['extracted_value'], 'पुरुष / Male')
        self.assertEqual(flds['gender']['normalized_value'], 'Male')

        # 2) Tricolor + red footer Aadhaar image where Tesseract skips the large bottom number -> DBNet hybrid recovers 6310 2407 7955 & masks it
        doc = pymupdf.open()
        p = doc.new_page(width=900, height=560)
        p.draw_rect(pymupdf.Rect(20, 20, 880, 540), fill=(0.93, 0.90, 0.86))
        p.draw_rect(pymupdf.Rect(160, 30, 740, 58), fill=(0.92, 0.62, 0.38))
        p.draw_rect(pymupdf.Rect(160, 58, 740, 88), fill=(0.45, 0.68, 0.45))
        p.draw_rect(pymupdf.Rect(50, 120, 210, 320), fill=(0.7, 0.75, 0.8))
        p.draw_rect(pymupdf.Rect(680, 170, 840, 330), fill=(0.25, 0.25, 0.25))
        p.insert_htmlbox(
            pymupdf.Rect(40, 28, 860, 530),
            '<div style="font-family: Arial, Nirmala UI; color:#111;">'
            '<div style="text-align:center;font-size:20px;font-weight:bold;">भारत सरकार<br>Government of India</div>'
            '<div style="margin-left:200px;margin-top:20px;font-size:20px;line-height:1.55;">'
            'सुनील राजेंद्र यादव<br>Sunil Rajendra Yadav<br>'
            'जन्म तारीख / DOB: 21/06/1999<br>पुरुष / Male</div>'
            '<div style="text-align:center;font-size:32px;font-weight:bold;margin-top:45px;">6310 2407 7955</div>'
            '<div style="text-align:center;font-size:26px;font-weight:bold;color:#b91c1c;margin-top:12px;">'
            'आधार - आम आदमी का अधिकार</div></div>',
        )
        pix = p.get_pixmap(dpi=150)
        raw = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
        bgr = cv2.cvtColor(raw, cv2.COLOR_RGBA2BGR if pix.n == 4 else cv2.COLOR_RGB2BGR)
        ok, enc = cv2.imencode('.jpg', bgr, [int(cv2.IMWRITE_JPEG_QUALITY), 88])
        self.assertTrue(ok)
        doc.close()

        f = SimpleUploadedFile('tricolor_aadhaar.jpg', enc.tobytes(), content_type='image/jpeg')
        up = self.client.post('/api/documents/upload/', {'document': f, 'document_type': 'PASSPORT'}, format='multipart')
        self.assertEqual(up.status_code, status.HTTP_201_CREATED)
        doc_id = up.data['data']['document']['id']
        self.client.post('/api/screenings/', {'document_id': doc_id}, format='json')

        ocr_res = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        self.assertEqual(ocr_res.status_code, status.HTTP_201_CREATED)
        res = ocr_res.data['data']['result']
        self.assertEqual(res['detected_document_type'], DocumentType.AADHAAR)
        self.assertEqual(res['classification_status'], ClassificationStatus.CLASSIFIED)
        res_fields = {rf['field_name']: rf for rf in res['fields']}
        self.assertIn('सुनील', res_fields['full_name']['extracted_value'])
        self.assertEqual(res_fields['date_of_birth']['extracted_value'], '21/06/1999')
        self.assertEqual(res_fields['gender']['normalized_value'], 'Male')
        self.assertEqual(res_fields['document_number']['extracted_value'], 'XXXX XXXX 7955')
        self.assertNotIn('6310 2407', res['raw_text'])
        # Document synced from PASSPORT default -> AADHAAR cleanly
        self.assertEqual(Document.objects.get(pk=doc_id).document_type, DocumentType.AADHAAR)
