"""Comprehensive Phase 4 forensic analysis, security, persistence, and false-positive tests."""

import hashlib
import io
import tempfile

import cv2
import numpy as np
import pymupdf
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image, ImageDraw
from rest_framework import status
from rest_framework.test import APITestCase

from apps.audit.models import AuditEventType, AuditLog
from apps.documents.models import Document, DocumentType
from apps.documents.storage import private_document_storage
from apps.forensics.models import (
    ForensicAnalysis,
    ForensicAnalysisStatus,
    ForensicDetectionType,
    ForensicFinding,
    ForensicFindingStatus,
)
from apps.forensics.services.copy_move import analyze_copy_move
from apps.forensics.services.ela import analyze_ela
from apps.forensics.services.metadata import analyze_metadata
from apps.forensics.services.stamp_analysis import analyze_stamps_and_signatures

User = get_user_model()


def _make_textured_doc_array(width: int = 900, height: int = 600, seed: int = 7) -> np.ndarray:
    """Create a realistic smooth-textured synthetic document background (no false-positive clones)."""
    rng = np.random.default_rng(seed)
    base = np.full((height, width, 3), (235, 239, 244), dtype=np.uint8)
    # Soft gradient + light paper noise
    grad = np.linspace(0, 14, width, dtype=np.uint8)[None, :, None]
    base = np.clip(base.astype(np.int16) - grad.astype(np.int16), 0, 255).astype(np.uint8)
    noise = rng.integers(-6, 7, size=(height, width, 3), dtype=np.int16)
    base = np.clip(base.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(base)
    draw = ImageDraw.Draw(img)
    draw.rectangle((40, 35, width - 40, height - 35), outline=(45, 70, 110), width=3)
    draw.text((70, 60), 'PASSPORT SAMPLE DOCUMENT', fill=(25, 45, 80))
    draw.text((70, 120), 'SURNAME: CARTER', fill=(30, 35, 45))
    draw.text((70, 160), 'GIVEN NAMES: EMILY ROSE', fill=(30, 35, 45))
    draw.text((70, 200), 'DOCUMENT NO: A84937261', fill=(30, 35, 45))
    draw.text((70, 240), 'DATE OF BIRTH: 14 MAR 1990', fill=(30, 35, 45))
    draw.text((70, 280), 'DATE OF EXPIRY: 21 OCT 2030', fill=(30, 35, 45))
    return np.asarray(img)


def _encode_image(arr: np.ndarray, fmt: str = 'JPEG', quality: int = 70, exif_bytes: bytes | None = None) -> bytes:
    buf = io.BytesIO()
    img = Image.fromarray(arr)
    kwargs = {'format': fmt}
    if fmt == 'JPEG':
        kwargs['quality'] = quality
        if exif_bytes:
            kwargs['exif'] = exif_bytes
    img.save(buf, **kwargs)
    return buf.getvalue()


def _build_pdf(metadata: dict | None = None, incremental_update: bool = False) -> bytes:
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=400)
    page.insert_text((50, 80), 'VERISHIELD TEST PDF DOCUMENT', fontsize=18)
    page.insert_text((50, 120), 'NAME: TEST SUBJECT', fontsize=12)
    if metadata:
        doc.set_metadata(metadata)
    raw = doc.tobytes()
    doc.close()
    if incremental_update:
        with tempfile.NamedTemporaryFile(suffix='.pdf', delete=False) as tf:
            tf.write(raw)
            tmp_pdf = tf.name
        try:
            with pymupdf.open(tmp_pdf) as d2:
                d2[0].insert_text((50, 180), 'ADDED REVISION LINE', fontsize=12)
                d2.saveIncr()
            with open(tmp_pdf, 'rb') as fh:
                raw = fh.read()
        finally:
            import os
            if os.path.exists(tmp_pdf):
                os.unlink(tmp_pdf)
    return raw


class Phase4ForensicsTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()

        self.user_a = User.objects.create_user(
            email='forensic.a@verishield.gov',
            full_name='Officer A',
            password='StrongPassword!2026',
        )
        self.user_b = User.objects.create_user(
            email='forensic.b@verishield.gov',
            full_name='Officer B',
            password='StrongPassword!2026',
        )
        self.client.force_authenticate(user=self.user_a)

    def tearDown(self):
        self.override.disable()
        self.temp_dir.cleanup()

    def _upload_doc(self, name: str, raw: bytes, content_type: str, doc_type: str = DocumentType.PASSPORT) -> str:
        upload = SimpleUploadedFile(name, raw, content_type=content_type)
        res = self.client.post(
            '/api/documents/upload/',
            {'document': upload, 'document_type': doc_type},
            format='multipart',
        )
        self.assertEqual(res.status_code, status.HTTP_201_CREATED, res.data)
        return res.data['data']['document']['id']

    def test_ela_clean_vs_spliced_jpeg_and_png_limitation(self):
        # Clean JPEG saved uniformly at quality 80
        clean_arr = _make_textured_doc_array(seed=11)
        clean_bytes = _encode_image(clean_arr, 'JPEG', quality=80)
        clean_out = analyze_ela(clean_bytes, 'image/jpeg', 'unit-clean-ela', quality=90)
        self.assertEqual(clean_out['findings'][0]['status'], ForensicFindingStatus.NO_ANOMALY_DETECTED)
        self.assertIn('ela_heatmap', clean_out['evidence_paths'])

        # Spliced JPEG: heavily compressed background (q=35) + crisp high-frequency un-compressed patch re-saved at q=98
        bg_bytes = _encode_image(clean_arr, 'JPEG', quality=35)
        with Image.open(io.BytesIO(bg_bytes)) as bg_img:
            tampered = np.asarray(bg_img.convert('RGB')).copy()
        rng = np.random.default_rng(99)
        patch = rng.integers(20, 240, size=(128, 128, 3), dtype=np.uint8)
        tampered[260:388, 520:648] = patch
        tampered_bytes = _encode_image(tampered, 'JPEG', quality=98)
        tamp_out = analyze_ela(tampered_bytes, 'image/jpeg', 'unit-tamp-ela', quality=90)
        self.assertEqual(tamp_out['findings'][0]['status'], ForensicFindingStatus.POTENTIAL_ANOMALY)
        self.assertIsNotNone(tamp_out['findings'][0]['bounding_box'])

        # PNG must return NOT_APPLICABLE instead of fabricating ELA scores
        png_bytes = _encode_image(clean_arr, 'PNG')
        png_out = analyze_ela(png_bytes, 'image/png', 'unit-png-ela')
        self.assertEqual(png_out['findings'][0]['status'], ForensicFindingStatus.NOT_APPLICABLE)
        self.assertIsNone(png_out['ela_gray'])
        self.assertEqual(png_out['evidence_paths'], {})

    def test_metadata_missing_editor_software_and_pdf_incremental_updates(self):
        # Stripped JPEG metadata -> UNKNOWN (NEEDS_REVIEW / INFO, never high severity)
        raw_clean = _encode_image(_make_textured_doc_array(seed=2), 'JPEG', quality=85)
        findings_missing = analyze_metadata(raw_clean, 'image/jpeg', 'stripped.jpg')
        self.assertEqual(findings_missing[0]['status'], ForensicFindingStatus.NEEDS_REVIEW)
        self.assertEqual(findings_missing[0]['algorithm_output']['metadata_status'], 'UNKNOWN')
        self.assertEqual(findings_missing[0]['severity'], 'INFO')

        # EXIF Software = Adobe Photoshop + reversed DateTime < DateTimeOriginal
        exif = Image.Exif()
        exif[0x0131] = 'Adobe Photoshop 25.0'
        exif[0x9003] = '2026:05:10 12:00:00'  # DateTimeOriginal
        exif[0x0132] = '2025:01:01 09:00:00'  # DateTime (earlier -> inconsistent)
        raw_edited = _encode_image(_make_textured_doc_array(seed=3), 'JPEG', quality=90, exif_bytes=exif.tobytes())
        findings_edited = analyze_metadata(raw_edited, 'image/jpeg', 'edited.jpg')
        titles = ' | '.join(f['title'] for f in findings_edited)
        self.assertIn('Photoshop', titles)
        self.assertIn('Timestamp', titles)
        self.assertTrue(all(f['status'] == ForensicFindingStatus.POTENTIAL_ANOMALY for f in findings_edited))

        # PDF metadata with editor producer & incremental update (%%EOF count > 1)
        pdf_bytes = _build_pdf(
            metadata={'creator': 'Adobe Photoshop PDF', 'creationDate': 'D:20260110100000Z', 'modDate': 'D:20260111100000Z'},
            incremental_update=True,
        )
        pdf_findings = analyze_metadata(pdf_bytes, 'application/pdf', 'edited.pdf')
        pdf_statuses = [f['status'] for f in pdf_findings]
        self.assertIn(ForensicFindingStatus.POTENTIAL_ANOMALY, pdf_statuses)
        self.assertIn(ForensicFindingStatus.NEEDS_REVIEW, pdf_statuses)
        self.assertGreater(pdf_findings[0]['algorithm_output']['eof_marker_count'], 1)

    def test_copy_move_cloned_region_vs_repetitive_grid_false_positive(self):
        rng = np.random.default_rng(42)
        base = _make_textured_doc_array(width=960, height=640, seed=42)
        bgr = cv2.cvtColor(base, cv2.COLOR_RGB2BGR)

        # Create a rich unique textured stamp-like patch and clone it verbatim to a distant location
        stamp = rng.integers(30, 230, size=(110, 110, 3), dtype=np.uint8)
        cv2.circle(stamp, (55, 55), 42, (20, 40, 180), 4)
        cv2.putText(stamp, 'VS', (25, 65), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (240, 240, 240), 3)
        bgr_cloned = bgr.copy()
        bgr_cloned[380:490, 140:250] = stamp
        bgr_cloned[380:490, 620:730] = stamp  # exact translation clone

        res_cloned = analyze_copy_move(bgr_cloned, 'unit-cm-clone')
        self.assertEqual(res_cloned['findings'][0]['status'], ForensicFindingStatus.POTENTIAL_ANOMALY)
        self.assertIn('copy_move_overlay', res_cloned['evidence_paths'])

        # Repetitive uniform checkerboard grid must NOT be flagged as a compact copy-move clone
        grid = np.full((600, 900, 3), 240, dtype=np.uint8)
        for y in range(0, 600, 40):
            for x in range(0, 900, 40):
                if ((x // 40) + (y // 40)) % 2 == 0:
                    cv2.rectangle(grid, (x, y), (x + 28, y + 28), (60, 80, 110), -1)
        res_grid = analyze_copy_move(grid, 'unit-cm-grid')
        self.assertEqual(res_grid['findings'][0]['status'], ForensicFindingStatus.NO_ANOMALY_DETECTED)

    def test_stamp_detection_flags_colored_ink_for_review(self):
        base = _make_textured_doc_array(seed=15)
        bgr = cv2.cvtColor(base, cv2.COLOR_RGB2BGR)
        cv2.ellipse(bgr, (680, 360), (95, 70), 12, 0, 360, (40, 40, 210), 6)
        cv2.putText(bgr, 'ARRIVED', (615, 368), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (40, 40, 210), 3)
        out = analyze_stamps_and_signatures(bgr, None, 'unit-stamp')
        self.assertEqual(out['findings'][0]['status'], ForensicFindingStatus.NEEDS_REVIEW)
        self.assertIn('stamp_overlay', out['evidence_paths'])
        self.assertFalse(out['findings'][0]['algorithm_output']['official_verification'])

    def test_end_to_end_api_persistence_ownership_evidence_and_original_preservation(self):
        raw_jpeg = _encode_image(_make_textured_doc_array(seed=77), 'JPEG', quality=85)
        doc_id = self._upload_doc('clean_passport.jpg', raw_jpeg, 'image/jpeg', DocumentType.PASSPORT)
        doc_obj = Document.objects.get(pk=doc_id)
        with private_document_storage.open_file(doc_obj.file_path) as fh:
            orig_sha = hashlib.sha256(fh.read()).hexdigest()

        # Run OCR first so TEXT_REGION couples with persisted OCRResult boxes
        ocr_res = self.client.post(f'/api/ocr/documents/{doc_id}/process/')
        self.assertEqual(ocr_res.status_code, status.HTTP_201_CREATED)

        # Trigger forensic analysis (version 1)
        res1 = self.client.post(f'/api/forensics/documents/{doc_id}/analyze/')
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED, res1.data)
        analysis_id = res1.data['data']['analysis']['id']
        self.assertEqual(res1.data['data']['analysis']['version'], 1)
        self.assertTrue(res1.data['data']['summary']['ocr_coupled'])
        self.assertIn('ela_heatmap', res1.data['data']['analysis']['evidence_urls'])

        finding_types = {f['detection_type'] for f in res1.data['data']['findings']}
        self.assertEqual(
            finding_types,
            {
                ForensicDetectionType.ELA,
                ForensicDetectionType.METADATA,
                ForensicDetectionType.COPY_MOVE,
                ForensicDetectionType.IMAGE_INTEGRITY,
                ForensicDetectionType.TEXT_REGION,
                ForensicDetectionType.PORTRAIT,
                ForensicDetectionType.STAMP_SIGNATURE,
            },
        )

        # Trigger version 2 -> verifies history preservation
        res2 = self.client.post(f'/api/forensics/documents/{doc_id}/analyze/')
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res2.data['data']['analysis']['version'], 2)
        self.assertEqual(ForensicAnalysis.objects.filter(document=doc_obj).count(), 2)
        self.assertEqual(ForensicFinding.objects.filter(analysis_id=analysis_id).count(), 7)

        # Original uploaded bytes MUST remain bit-for-bit identical
        with private_document_storage.open_file(doc_obj.file_path) as fh:
            after_sha = hashlib.sha256(fh.read()).hexdigest()
        self.assertEqual(orig_sha, after_sha)

        # Owner can retrieve results, details, findings, and private evidence PNG
        self.assertEqual(self.client.get(f'/api/forensics/documents/{doc_id}/results/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(f'/api/forensics/analyses/{analysis_id}/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(f'/api/forensics/analyses/{analysis_id}/findings/').status_code, status.HTTP_200_OK)
        ev_res = self.client.get(f'/api/forensics/analyses/{analysis_id}/evidence/ela_heatmap/')
        self.assertEqual(ev_res.status_code, status.HTTP_200_OK)
        self.assertEqual(ev_res['Content-Type'], 'image/png')
        self.assertEqual(ev_res['X-Content-Type-Options'], 'nosniff')
        self.assertIn('no-store', ev_res['Cache-Control'])
        for closer in list(getattr(ev_res, '_resource_closers', [])):
            closer()

        # Path traversal / invalid evidence key rejected
        self.assertEqual(
            self.client.get(f'/api/forensics/analyses/{analysis_id}/evidence/..%2Fsecret/').status_code,
            status.HTTP_404_NOT_FOUND,
        )

        # Audit events recorded without document text
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.FORENSIC_ANALYSIS_STARTED, entity_id=analysis_id).exists())
        completed_audit = AuditLog.objects.get(event_type=AuditEventType.FORENSIC_ANALYSIS_COMPLETED, entity_id=analysis_id)
        self.assertNotIn('CARTER', str(completed_audit.metadata))

        # Other authenticated user rejected with 403
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.post(f'/api/forensics/documents/{doc_id}/analyze/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/forensics/documents/{doc_id}/results/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/forensics/analyses/{analysis_id}/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(
            self.client.get(f'/api/forensics/analyses/{analysis_id}/evidence/ela_heatmap/').status_code,
            status.HTTP_403_FORBIDDEN,
        )

        # Unauthenticated rejected with 401
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.post(f'/api/forensics/documents/{doc_id}/analyze/').status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(
            self.client.get(f'/api/forensics/analyses/{analysis_id}/evidence/ela_heatmap/').status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_synthetic_false_positive_rate_measurement(self):
        # Evaluate 5 unmodified clean JPEGs vs 3 JPEG-spliced documents on ELA module
        clean_fp = 0
        for s in (101, 102, 103, 104, 105):
            raw = _encode_image(_make_textured_doc_array(seed=s), 'JPEG', quality=82)
            out = analyze_ela(raw, 'image/jpeg', f'eval-clean-{s}', quality=90)
            if out['findings'][0]['status'] == ForensicFindingStatus.POTENTIAL_ANOMALY:
                clean_fp += 1

        tampered_tp = 0
        for s in (201, 202, 203):
            bg_raw = _encode_image(_make_textured_doc_array(seed=s), 'JPEG', quality=35)
            with Image.open(io.BytesIO(bg_raw)) as bg:
                arr = np.asarray(bg.convert('RGB')).copy()
            rng = np.random.default_rng(s + 50)
            arr[240:368, 500:628] = rng.integers(15, 245, size=(128, 128, 3), dtype=np.uint8)
            raw = _encode_image(arr, 'JPEG', quality=98)
            out = analyze_ela(raw, 'image/jpeg', f'eval-tamp-{s}', quality=90)
            if out['findings'][0]['status'] == ForensicFindingStatus.POTENTIAL_ANOMALY:
                tampered_tp += 1

        self.assertEqual(clean_fp, 0, f'Expected 0 false positives on clean synthetic JPEGs, got {clean_fp}/5')
        self.assertEqual(tampered_tp, 3, f'Expected 3/3 true positives on spliced synthetic JPEGs, got {tampered_tp}/3')

    def _build_multipage_pdf(self, pages_spec: list[dict]) -> bytes:
        doc = pymupdf.open()
        for spec in pages_spec:
            page = doc.new_page(width=spec['width'], height=spec['height'])
            page.insert_text((45, 70), spec.get('text', 'VERISHIELD MULTIPAGE PDF'), fontsize=16)
            if spec.get('draw_red_stamp'):
                cx, cy = spec['width'] * 0.72, spec['height'] * 0.55
                page.draw_oval(
                    pymupdf.Rect(cx - 55, cy - 55, cx + 55, cy + 55),
                    color=(0.85, 0.12, 0.12),
                    width=5,
                )
                page.insert_text((cx - 34, cy + 5), 'STAMP', fontsize=14, color=(0.85, 0.12, 0.12))
            if spec.get('draw_signature_line'):
                y0 = spec['height'] * 0.72
                page.draw_line((60, y0), (240, y0 - 6), color=(0.08, 0.15, 0.75), width=3)
                page.draw_line((90, y0 + 18), (275, y0 - 14), color=(0.08, 0.15, 0.75), width=3)
        raw = doc.tobytes()
        doc.close()
        return raw

    def test_single_and_multipage_pdf_original_rendering_and_strict_page_sync(self):
        # 1-page PDF metadata & PNG rendering
        one_page_pdf = self._build_multipage_pdf([{'width': 595, 'height': 842, 'text': 'SINGLE PAGE PORTRAIT'}])
        single_id = self._upload_doc('single.pdf', one_page_pdf, 'application/pdf', DocumentType.OTHER)
        single_meta = self.client.get(f'/api/documents/{single_id}/pages/')
        self.assertEqual(single_meta.status_code, status.HTTP_200_OK, single_meta.data)
        self.assertEqual(single_meta.data['data']['page_count'], 1)
        self.assertEqual(single_meta.data['data']['pages'][0]['orientation'], 'portrait')
        single_png = self.client.get(f'/api/documents/{single_id}/pages/1/')
        self.assertEqual(single_png.status_code, status.HTTP_200_OK)
        self.assertEqual(single_png['Content-Type'], 'image/png')
        self.assertEqual(single_png['X-Page-Number'], '1')
        self.assertEqual(single_png['X-Page-Count'], '1')
        self.assertEqual(single_png['X-Content-Type-Options'], 'nosniff')
        self.assertIn('no-store', single_png['Cache-Control'])

        # 3-page PDF with mixed dimensions + portrait & landscape pages
        multi_pdf = self._build_multipage_pdf(
            [
                {'width': 595, 'height': 842, 'text': 'PAGE 1 PORTRAIT CLEAN'},
                {'width': 842, 'height': 595, 'text': 'PAGE 2 LANDSCAPE STAMP', 'draw_red_stamp': True},
                {'width': 480, 'height': 640, 'text': 'PAGE 3 SMALL PORTRAIT', 'draw_signature_line': True},
            ]
        )
        multi_id = self._upload_doc('multipage_mixed.pdf', multi_pdf, 'application/pdf', DocumentType.OTHER)
        doc_obj = Document.objects.get(pk=multi_id)
        with private_document_storage.open_file(doc_obj.file_path) as fh:
            orig_sha = hashlib.sha256(fh.read()).hexdigest()

        # Verify page metadata reflects exact mixed orientations
        meta_res = self.client.get(f'/api/documents/{multi_id}/pages/')
        self.assertEqual(meta_res.status_code, status.HTTP_200_OK)
        self.assertEqual(meta_res.data['data']['page_count'], 3)
        orientations = [p['orientation'] for p in meta_res.data['data']['pages']]
        self.assertEqual(orientations, ['portrait', 'landscape', 'portrait'])

        # Render each page and verify distinct pixel dimensions match portrait/landscape
        p1_png = self.client.get(f'/api/documents/{multi_id}/pages/1/')
        p2_png = self.client.get(f'/api/documents/{multi_id}/pages/2/')
        self.assertEqual(p1_png.status_code, status.HTTP_200_OK)
        self.assertEqual(p2_png.status_code, status.HTTP_200_OK)
        with Image.open(io.BytesIO(p1_png.content)) as im1, Image.open(io.BytesIO(p2_png.content)) as im2:
            w1, h1 = im1.size
            w2, h2 = im2.size
        self.assertGreater(h1, w1)
        self.assertGreater(w2, h2)

        # Out-of-range page rejected honestly
        self.assertEqual(self.client.get(f'/api/documents/{multi_id}/pages/99/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(f'/api/documents/{multi_id}/pages/0/').status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(
            self.client.post(f'/api/forensics/documents/{multi_id}/analyze/', {'page': 99}, format='json').status_code,
            status.HTTP_400_BAD_REQUEST,
        )
        self.assertEqual(
            self.client.get(f'/api/forensics/documents/{multi_id}/results/?page=99').status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        # Analyze ONLY page 1 -> page 2 query MUST return analysis: None (never page 1's overlay!)
        an1 = self.client.post(f'/api/forensics/documents/{multi_id}/analyze/', {'page': 1}, format='json')
        self.assertEqual(an1.status_code, status.HTTP_201_CREATED, an1.data)
        an1_id = an1.data['data']['analysis']['id']
        self.assertEqual(an1.data['data']['analyzed_page'], 1)
        self.assertEqual(an1.data['data']['page_count'], 3)

        # Verify ELA is NOT_APPLICABLE for PDF
        p1_findings = {f['detection_type']: f for f in an1.data['data']['findings']}
        self.assertEqual(p1_findings[ForensicDetectionType.ELA]['status'], ForensicFindingStatus.NOT_APPLICABLE)
        # Verify Image Integrity distinguishes PDF rendered page & page number
        p1_integrity_out = p1_findings[ForensicDetectionType.IMAGE_INTEGRITY]['algorithm_output']
        self.assertEqual(p1_integrity_out['source_type'], 'pdf_rendered_page')
        self.assertEqual(p1_integrity_out['page_num'], 1)

        # Strict isolation check before analyzing page 2
        res_p2_empty = self.client.get(f'/api/forensics/documents/{multi_id}/results/?page=2')
        self.assertEqual(res_p2_empty.status_code, status.HTTP_200_OK)
        self.assertIsNone(res_p2_empty.data['data']['analysis'])
        self.assertEqual(res_p2_empty.data['data']['findings'], [])
        self.assertEqual(res_p2_empty.data['data']['analyzed_pages'], [1])
        self.assertEqual(res_p2_empty.data['data']['requested_page'], 2)

        # Now analyze page 2 (landscape + red circular stamp)
        an2 = self.client.post(f'/api/forensics/documents/{multi_id}/analyze/', {'page': 2}, format='json')
        self.assertEqual(an2.status_code, status.HTTP_201_CREATED, an2.data)
        an2_id = an2.data['data']['analysis']['id']
        self.assertNotEqual(an1_id, an2_id)
        p2_findings = {f['detection_type']: f for f in an2.data['data']['findings']}
        self.assertEqual(p2_findings[ForensicDetectionType.IMAGE_INTEGRITY]['algorithm_output']['page_num'], 2)
        self.assertEqual(p2_findings[ForensicDetectionType.IMAGE_INTEGRITY]['algorithm_output']['source_type'], 'pdf_rendered_page')
        self.assertEqual(p2_findings[ForensicDetectionType.STAMP_SIGNATURE]['status'], ForensicFindingStatus.NEEDS_REVIEW)

        # Verify pixel-exact coordinate alignment between original page 2 PNG and page 2 forensic overlay PNG
        ev_p2 = self.client.get(f'/api/forensics/analyses/{an2_id}/evidence/stamp_overlay/')
        self.assertEqual(ev_p2.status_code, status.HTTP_200_OK)
        overlay_bytes = b''.join(ev_p2.streaming_content)
        for closer in list(getattr(ev_p2, '_resource_closers', [])):
            closer()
        with Image.open(io.BytesIO(overlay_bytes)) as ov_im:
            self.assertEqual(ov_im.size, (w2, h2), 'Original PDF page and forensic overlay dimensions must match exactly')

        # Strict page lookup returns the exact matching analysis for page 1 vs page 2 vs unanalyzed page 3
        res_p1 = self.client.get(f'/api/forensics/documents/{multi_id}/results/?page=1')
        res_p2 = self.client.get(f'/api/forensics/documents/{multi_id}/results/?page=2')
        res_p3 = self.client.get(f'/api/forensics/documents/{multi_id}/results/?page=3')
        self.assertEqual(res_p1.data['data']['analysis']['id'], an1_id)
        self.assertEqual(res_p2.data['data']['analysis']['id'], an2_id)
        self.assertIsNone(res_p3.data['data']['analysis'])
        self.assertEqual(res_p2.data['data']['analyzed_pages'], [1, 2])

        # Original PDF bytes MUST remain bit-for-bit identical
        with private_document_storage.open_file(doc_obj.file_path) as fh:
            after_sha = hashlib.sha256(fh.read()).hexdigest()
        self.assertEqual(orig_sha, after_sha)

        # Auth & ownership checks on /pages/ and /pages/{n}/
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.get(f'/api/documents/{multi_id}/pages/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/documents/{multi_id}/pages/1/').status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(f'/api/documents/{multi_id}/pages/').status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.get(f'/api/documents/{multi_id}/pages/1/').status_code, status.HTTP_401_UNAUTHORIZED)

    def test_stamp_analysis_region_classification_heuristics(self):
        # Circular red seal -> stamp_candidate
        seal_img = np.full((600, 900, 3), 245, dtype=np.uint8)
        cv2.circle(seal_img, (450, 300), 85, (30, 30, 210), 8)
        cv2.putText(seal_img, 'OK', (420, 310), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (30, 30, 210), 3)
        seal_out = analyze_stamps_and_signatures(seal_img, None, 'unit-cls-seal')
        self.assertEqual(seal_out['findings'][0]['status'], ForensicFindingStatus.NEEDS_REVIEW)
        seal_candidates = seal_out['findings'][0]['algorithm_output']['regions']
        self.assertTrue(any(c['region_classification'] == 'stamp_candidate' for c in seal_candidates))
        self.assertTrue(all('circularity' in c for c in seal_candidates))

        # Wide thin blue handwritten-like stroke (aspect ~2.45, low ink density) -> handwritten_ink_or_signature
        sig_img = np.full((600, 900, 3), 245, dtype=np.uint8)
        pts = np.array([[220, 360], [275, 225], [335, 360], [395, 235], [465, 355], [535, 240], [575, 350]], dtype=np.int32)
        cv2.polylines(sig_img, [pts], isClosed=False, color=(200, 45, 25), thickness=6)
        sig_out = analyze_stamps_and_signatures(sig_img, None, 'unit-cls-sig')
        self.assertEqual(sig_out['findings'][0]['status'], ForensicFindingStatus.NEEDS_REVIEW)
        sig_candidates = sig_out['findings'][0]['algorithm_output']['regions']
        self.assertTrue(
            any(c['region_classification'] in {'handwritten_ink_or_signature', 'other_colored_region'} for c in sig_candidates)
        )
        self.assertFalse(sig_out['findings'][0]['algorithm_output']['official_verification'])
