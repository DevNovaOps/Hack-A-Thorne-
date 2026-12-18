"""Multilingual OCR, script/language detection, RTL handling, CER/WER, and MySQL persistence tests."""

import tempfile
import unicodedata

import pymupdf
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.ocr.models import ExtractedField, OCRJob, OCRResult
from apps.ocr.services.language import detect_language_and_script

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


def _render_multilingual_png(html_lines: list[str], rtl: bool = False) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=920, height=580)
    rect = pymupdf.Rect(40, 40, 880, 540)
    dir_attr = ' dir="rtl"' if rtl else ''
    body = '<br>'.join(html_lines)
    html = (
        f'<div{dir_attr} style="font-family: Arial, Nirmala UI, Tahoma, Segoe UI, sans-serif; '
        f'font-size: 20px; line-height: 1.65; color: #111827;">{body}</div>'
    )
    page.insert_htmlbox(rect, html)
    pix = page.get_pixmap(dpi=150)
    png_bytes = pix.tobytes('png')
    doc.close()
    return png_bytes


class MultilingualOCRTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()

        self.user = User.objects.create_user(
            email='multi.officer@verishield.gov',
            full_name='Multilingual Officer',
            password='StrongPassword#2026',
        )
        self.client.force_authenticate(user=self.user)

    def tearDown(self):
        self.override.disable()
        self.temp_dir.cleanup()

    def _upload_and_process(self, filename: str, png_bytes: bytes, doc_type: str = 'NATIONAL_ID', payload=None):
        f = SimpleUploadedFile(filename, png_bytes, content_type='image/png')
        up = self.client.post('/api/documents/upload/', {'document': f, 'document_type': doc_type}, format='multipart')
        self.assertEqual(up.status_code, status.HTTP_201_CREATED)
        doc_id = up.data['data']['document']['id']
        self.client.post('/api/screenings/', {'document_id': doc_id}, format='json')
        res = self.client.post(f'/api/ocr/documents/{doc_id}/process/', payload or {}, format='json')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        return doc_id, res.data['data']

    def test_language_and_script_identification_boundaries(self):
        # Pure numbers / codes must NOT guess a language
        unk = detect_language_and_script('1234-5678 / 9012')
        self.assertEqual(unk['detected_language'], 'unknown')
        self.assertEqual(unk['detected_script'], 'UNKNOWN')

        # Short ambiguous Latin token must not fabricate English confidence
        short_lat = detect_language_and_script('A1 B2')
        self.assertEqual(short_lat['detected_script'], 'LATIN')
        self.assertEqual(short_lat['detected_language'], 'unknown')

        # French vs English distinction on same LATIN script
        fr = detect_language_and_script('RÉPUBLIQUE FRANÇAISE\nNuméro du document: FR9920184\nDate de naissance: 08/07/1991')
        self.assertEqual(fr['detected_script'], 'LATIN')
        self.assertEqual(fr['detected_language'], 'fr')

    def test_english_and_european_latin_documents(self):
        en_lines = [
            'PASSPORT UNITED KINGDOM',
            'Surname: CARTER',
            'Given Names: EMILY ROSE',
            'Passport No: P84937261',
            'Nationality: BRITISH',
            'Date of Birth: 14/03/1990',
            'Date of Expiry: 21/10/2030',
        ]
        _, en_data = self._upload_and_process('en_doc.png', _render_multilingual_png(en_lines), 'PASSPORT')
        en_res = en_data['result']
        self.assertEqual(en_res['detected_language'], 'en')
        self.assertEqual(en_res['detected_script'], 'LATIN')
        self.assertFalse(en_res['is_rtl'])
        en_cer, en_wer = _cer_wer(' '.join(en_lines), en_res['raw_text'])
        self.assertLessEqual(en_cer, 5.0)
        self.assertLessEqual(en_wer, 15.0)

        # French with accents preserved
        fr_lines = [
            'RÉPUBLIQUE FRANÇAISE PASSEPORT',
            'Nom: LEFÈVRE',
            'Prénoms: CAMILLE ÉLODIE',
            'Numéro du document: FR9920184',
            'Date de naissance: 08/07/1991',
            'Nationalité: FRANÇAISE',
            "Date d'expiration: 15/09/2032",
        ]
        _, fr_data = self._upload_and_process('fr_doc.png', _render_multilingual_png(fr_lines), 'PASSPORT')
        fr_res = fr_data['result']
        self.assertEqual(fr_res['detected_language'], 'fr')
        self.assertEqual(fr_res['detected_script'], 'LATIN')
        fr_fields = {f['field_name']: f for f in fr_res['fields']}
        self.assertIn('ÉLODIE', fr_fields['full_name']['extracted_value'])
        self.assertEqual(fr_fields['document_number']['extracted_value'], 'FR9920184')
        fr_cer, _ = _cer_wer(' '.join(fr_lines), fr_res['raw_text'])
        self.assertLessEqual(fr_cer, 5.0)

        # Spanish with Ñ and accents preserved
        es_lines = [
            'REINO DE ESPAÑA PASAPORTE',
            'Nombre completo: SOFÍA MARTÍNEZ LÓPEZ',
            'Número de documento: ES7731092',
            'Fecha de nacimiento: 22/11/1993',
            'Nacionalidad: ESPAÑOLA',
            'Fecha de caducidad: 30/06/2031',
        ]
        _, es_data = self._upload_and_process('es_doc.png', _render_multilingual_png(es_lines), 'PASSPORT')
        es_res = es_data['result']
        self.assertEqual(es_res['detected_language'], 'es')
        self.assertEqual(es_res['detected_script'], 'LATIN')
        es_fields = {f['field_name']: f for f in es_res['fields']}
        self.assertEqual(es_fields['document_number']['extracted_value'], 'ES7731092')
        self.assertIn('SOFÍA', es_fields['full_name']['extracted_value'])
        es_cer, _ = _cer_wer(' '.join(es_lines), es_res['raw_text'])
        self.assertLessEqual(es_cer, 5.0)

    def test_hindi_devanagari_unicode_and_identity_preservation(self):
        hi_lines = [
            'भारत गणराज्य पहचान पत्र',
            'पूरा नाम: राजेश कुमार शर्मा',
            'पहचान संख्या: IN48291034',
            'जन्म तिथि: 15/08/1992',
            'लिंग: पुरुष',
            'राष्ट्रीयता: भारतीय',
            'जारी करने की तिथि: 01/01/2020',
            'समाप्ति तिथि: 31/12/2030',
        ]
        doc_id, data = self._upload_and_process(
            'hindi_id.png',
            _render_multilingual_png(hi_lines),
            'NATIONAL_ID',
            payload={'translate': True},
        )
        res = data['result']
        self.assertEqual(res['detected_language'], 'hi')
        self.assertEqual(res['detected_script'], 'DEVANAGARI')
        self.assertFalse(res['is_rtl'])
        self.assertIn('Tesseract', data['job']['engine_name'])
        self.assertIn('hin', data['job']['model_version'])

        hi_cer, _ = _cer_wer(' '.join(hi_lines), res['raw_text'])
        self.assertLessEqual(hi_cer, 10.0)

        fields = {f['field_name']: f for f in res['fields']}
        # Original Hindi Unicode value preserved (never overwritten by transliteration/translation)
        self.assertIn('राजेश', fields['full_name']['extracted_value'])
        self.assertTrue(fields['full_name']['transliterated_value'])
        self.assertEqual(fields['date_of_birth']['extracted_value'], '15/08/1992')
        self.assertEqual(fields['sex']['extracted_value'], 'पुरुष')
        self.assertEqual(fields['sex']['translated_value'], 'Male')
        self.assertEqual(fields['nationality']['extracted_value'], 'भारतीय')
        self.assertEqual(fields['nationality']['translated_value'], 'Indian')

        # Verify MySQL DB persistence + GET results endpoint
        db_result = OCRResult.objects.get(document_id=doc_id)
        self.assertEqual(db_result.detected_language, 'hi')
        self.assertEqual(db_result.detected_script, 'DEVANAGARI')
        self.assertTrue(ExtractedField.objects.filter(ocr_result=db_result, field_name='full_name', source_language='hi').exists())

        get_res = self.client.get(f'/api/ocr/documents/{doc_id}/results/')
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)
        self.assertEqual(get_res.data['data']['result']['detected_language'], 'hi')

    def test_gujarati_unicode_extraction_and_persistence(self):
        gu_lines = [
            'ભારત પ્રજાસત્તાક ઓળખ કાર્ડ',
            'પૂરું નામ: પટેલ આરવ મહેશ',
            'દસ્તાવેજ નંબર: GJ74829104',
            'જન્મ તારીખ: 12/04/1995',
            'રાષ્ટ્રીયતા: ભારતીય',
            'જારી તારીખ: 10/02/2021',
            'અંતિમ તારીખ: 09/02/2031',
        ]
        doc_id, data = self._upload_and_process('gujarati_id.png', _render_multilingual_png(gu_lines), 'NATIONAL_ID')
        res = data['result']
        self.assertEqual(res['detected_language'], 'gu')
        self.assertEqual(res['detected_script'], 'GUJARATI')
        self.assertIn('guj', data['job']['model_version'])

        gu_cer, _ = _cer_wer(' '.join(gu_lines), res['raw_text'])
        self.assertLessEqual(gu_cer, 10.0)

        fields = {f['field_name']: f for f in res['fields']}
        self.assertIn('પટેલ', fields['full_name']['extracted_value'])
        self.assertEqual(fields['document_number']['extracted_value'], 'GJ74829104')
        self.assertEqual(fields['date_of_birth']['extracted_value'], '12/04/1995')
        self.assertEqual(fields['nationality']['extracted_value'], 'ભારતીય')
        self.assertTrue(OCRJob.objects.filter(document_id=doc_id, model_version__icontains='guj').exists())

    def test_arabic_rtl_document_and_mixed_bilingual_document(self):
        ar_lines = [
            'الاسم الكامل: أحمد محمد علي',
            'رقم الجواز: EG55443322',
            'تاريخ الميلاد: 20/05/1988',
            'تاريخ الإصدار: 15/03/2022',
            'تاريخ الانتهاء: 14/03/2029',
        ]
        _, ar_data = self._upload_and_process(
            'arabic_passport.png',
            _render_multilingual_png(ar_lines, rtl=True),
            'PASSPORT',
            payload={'language': 'ar'},
        )
        ar_res = ar_data['result']
        self.assertEqual(ar_res['detected_language'], 'ar')
        self.assertEqual(ar_res['detected_script'], 'ARABIC')
        self.assertTrue(ar_res['is_rtl'])

        ar_fields = {f['field_name']: f for f in ar_res['fields']}
        self.assertIn('أحمد', ar_fields['full_name']['extracted_value'])
        self.assertEqual(ar_fields['date_of_birth']['extracted_value'], '20/05/1988')
        self.assertEqual(ar_fields['issue_date']['extracted_value'], '15/03/2022')
        self.assertEqual(ar_fields['expiry_date']['extracted_value'], '14/03/2029')

        # Mixed Hindi + English bilingual identity document
        mixed_lines = [
            'भारत सरकार GOVERNMENT OF INDIA',
            'पूरा नाम: अनन्या वर्मा',
            'Document No: IND90817263',
            'Date of Birth: 05/09/1996',
            'राष्ट्रीयता: भारतीय',
        ]
        _, mix_data = self._upload_and_process('mixed_hi_en.png', _render_multilingual_png(mixed_lines), 'NATIONAL_ID')
        mix_res = mix_data['result']
        self.assertTrue(mix_res['is_mixed_language'])
        self.assertIn('DEVANAGARI', mix_res['language_details'].get('scripts', []))
        self.assertIn('LATIN', mix_res['language_details'].get('scripts', []))
        mix_fields = {f['field_name']: f for f in mix_res['fields']}
        self.assertIn('अनन्या', mix_fields['full_name']['extracted_value'])
        self.assertEqual(mix_fields['document_number']['extracted_value'], 'IND90817263')
