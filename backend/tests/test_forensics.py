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
