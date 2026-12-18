"""Comprehensive tests for private document uploads, screening cases, ownership, and audit logs."""

import io
import tempfile
import uuid

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework import status
from rest_framework.test import APITestCase

from apps.audit.models import AuditEventType, AuditLog
from apps.documents.models import Document
from apps.documents.storage import PrivateDocumentStorage
from apps.screenings.models import ScreeningStatus

User = get_user_model()


def _make_image_bytes(fmt='PNG', color=(10, 120, 220)) -> bytes:
    buf = io.BytesIO()
    img = Image.new('RGB', (40, 40), color=color)
    img.save(buf, format=fmt)
    return buf.getvalue()


def _make_pdf_bytes() -> bytes:
    return b'%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n'


class DocumentAndScreeningAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.temp_dir = tempfile.TemporaryDirectory()
        self.override = override_settings(PRIVATE_MEDIA_ROOT=self.temp_dir.name)
        self.override.enable()
        self.storage = PrivateDocumentStorage(base_location=self.temp_dir.name)

        self.user_a = User.objects.create_user(
            email='officer.a@verishield.gov',
            full_name='Officer Alpha',
            password='StrongPassword#2026',
        )
        self.user_b = User.objects.create_user(
            email='officer.b@verishield.gov',
            full_name='Officer Beta',
            password='StrongPassword#2026',
        )

        self.upload_url = '/api/documents/upload/'
        self.documents_url = '/api/documents/'
        self.screenings_url = '/api/screenings/'
        self.cases_url = '/api/cases/'

    def tearDown(self):
        self.override.disable()
        self.temp_dir.cleanup()

    def _auth_as(self, user):
        self.client.force_authenticate(user=user)

    def _upload_sample_png(self, user=None, name='passport_scan.png', doc_type='PASSPORT'):
        if user is not None:
            self._auth_as(user)
        file_obj = SimpleUploadedFile(name, _make_image_bytes('PNG'), content_type='image/png')
        return self.client.post(
            self.upload_url,
            {'document': file_obj, 'document_type': doc_type, 'document_number': 'P1234567'},
            format='multipart',
        )

    def test_unauthenticated_upload_rejected(self):
        file_obj = SimpleUploadedFile('scan.png', _make_image_bytes('PNG'), content_type='image/png')
        res = self.client.post(self.upload_url, {'document': file_obj}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertFalse(res.data['success'])

    def test_successful_document_upload_jpeg_png_pdf(self):
        self._auth_as(self.user_a)

        res_png = self._upload_sample_png(name='my_passport.png', doc_type='PASSPORT')
        self.assertEqual(res_png.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res_png.data['success'])
        doc_png = res_png.data['data']['document']
        self.assertEqual(doc_png['mime_type'], 'image/png')
        self.assertEqual(doc_png['document_type'], 'PASSPORT')
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.DOCUMENT_UPLOADED).exists())

        jpg_file = SimpleUploadedFile('license.jpg', _make_image_bytes('JPEG'), content_type='image/jpeg')
        res_jpg = self.client.post(
            self.upload_url,
            {'document': jpg_file, 'document_type': 'Driving Licence'},
            format='multipart',
        )
        self.assertEqual(res_jpg.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_jpg.data['data']['document']['document_type'], 'DRIVING_LICENSE')

        pdf_file = SimpleUploadedFile('visa.pdf', _make_pdf_bytes(), content_type='application/pdf')
        res_pdf = self.client.post(
            self.upload_url,
            {'document': pdf_file, 'document_type': 'VISA'},
            format='multipart',
        )
        self.assertEqual(res_pdf.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res_pdf.data['data']['document']['mime_type'], 'application/pdf')

    def test_unsupported_file_extension_rejected(self):
        self._auth_as(self.user_a)
        bad_file = SimpleUploadedFile('payload.txt', b'hello world', content_type='text/plain')
        res = self.client.post(self.upload_url, {'document': bad_file}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res.data['success'])

    @override_settings(MAX_DOCUMENT_UPLOAD_SIZE=128)
    def test_oversized_file_rejected(self):
        self._auth_as(self.user_a)
        large_png = SimpleUploadedFile('big.png', _make_image_bytes('PNG'), content_type='image/png')
        res = self.client.post(self.upload_url, {'document': large_png}, format='multipart')
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(res.data['success'])

    def test_invalid_file_signature_rejected(self):
        self._auth_as(self.user_a)
        spoofed_pdf = SimpleUploadedFile('fake.pdf', b'NOT_A_REAL_PDF_FILE', content_type='application/pdf')
        res_pdf = self.client.post(self.upload_url, {'document': spoofed_pdf}, format='multipart')
        self.assertEqual(res_pdf.status_code, status.HTTP_400_BAD_REQUEST)

        spoofed_png = SimpleUploadedFile('fake.png', _make_image_bytes('JPEG'), content_type='image/png')
        res_png = self.client.post(self.upload_url, {'document': spoofed_png}, format='multipart')
        self.assertEqual(res_png.status_code, status.HTTP_400_BAD_REQUEST)

    def test_private_storage_path_traversal_blocked(self):
        with self.assertRaises(DjangoValidationError):
            self.storage._safe_resolve('../../etc/passwd')

    def test_document_listing_retrieval_streaming_and_ownership(self):
        res_a = self._upload_sample_png(user=self.user_a, name='alpha_doc.png')
        doc_a_id = res_a.data['data']['document']['id']
        doc_a_obj = Document.objects.get(pk=doc_a_id)

        # Stored filename is randomized (not original filename) and exists in private storage
        self.assertNotEqual(doc_a_obj.stored_filename, 'alpha_doc.png')
        self.assertTrue(PrivateDocumentStorage(self.temp_dir.name).exists(doc_a_obj.file_path))

        # Public /media/ URL does NOT serve private document
        public_media_res = self.client.get(f'/media/{doc_a_obj.file_path}')
        self.assertEqual(public_media_res.status_code, status.HTTP_404_NOT_FOUND)

        # User A can list, retrieve, and stream their own document
        list_a = self.client.get(self.documents_url)
        self.assertEqual(list_a.status_code, status.HTTP_200_OK)
        self.assertEqual(len(list_a.data['data']['documents']), 1)

        detail_a = self.client.get(f'/api/documents/{doc_a_id}/')
        self.assertEqual(detail_a.status_code, status.HTTP_200_OK)

        stream_a = self.client.get(f'/api/documents/{doc_a_id}/content/')
        self.assertEqual(stream_a.status_code, status.HTTP_200_OK)
        self.assertEqual(stream_a.headers.get('X-Content-Type-Options'), 'nosniff')
        self.assertEqual(stream_a.headers.get('Cache-Control'), 'private, no-store')
        stream_bytes = b''.join(stream_a.streaming_content)
        self.assertGreater(len(stream_bytes), 0)
        if getattr(stream_a, 'file_to_stream', None):
            stream_a.file_to_stream.close()

        # User B cannot list, retrieve, stream, or delete User A's document
        self._auth_as(self.user_b)
        list_b = self.client.get(self.documents_url)
        self.assertEqual(len(list_b.data['data']['documents']), 0)
        self.assertEqual(self.client.get(f'/api/documents/{doc_a_id}/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get(f'/api/documents/{doc_a_id}/content/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.delete(f'/api/documents/{doc_a_id}/').status_code, status.HTTP_403_FORBIDDEN)

    def test_document_deletion_and_audit(self):
        res_a = self._upload_sample_png(user=self.user_a, name='to_delete.png')
        doc_id = res_a.data['data']['document']['id']
        rel_path = Document.objects.get(pk=doc_id).file_path

        del_res = self.client.delete(f'/api/documents/{doc_id}/')
        self.assertEqual(del_res.status_code, status.HTTP_200_OK)
        self.assertFalse(Document.objects.filter(pk=doc_id).exists())
        self.assertFalse(PrivateDocumentStorage(self.temp_dir.name).exists(rel_path))
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.DOCUMENT_DELETED).exists())

    def test_screening_creation_validation_cases_and_audit(self):
        doc_res = self._upload_sample_png(user=self.user_a, name='case_passport.png')
        doc_id = doc_res.data['data']['document']['id']

        # Create screening case
        scr_res = self.client.post(
            self.screenings_url,
            {
                'document_id': doc_id,
                'screening_type': 'Identity & Document Screening',
                'remarks': 'Initial intake verified',
            },
            format='json',
        )
        self.assertEqual(scr_res.status_code, status.HTTP_201_CREATED)
        screening = scr_res.data['data']['screening']
        self.assertEqual(screening['screening_status'], ScreeningStatus.PENDING)
        self.assertIsNone(screening['risk_score'])
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.SCREENING_CREATED).exists())

        # Duplicate active screening for same document rejected
        dup_res = self.client.post(self.screenings_url, {'document_id': doc_id}, format='json')
        self.assertEqual(dup_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Invalid document UUID rejected
        bad_doc_res = self.client.post(
            self.screenings_url,
            {'document_id': str(uuid.uuid4())},
            format='json',
        )
        self.assertEqual(bad_doc_res.status_code, status.HTTP_400_BAD_REQUEST)

        # Document referenced by screening cannot be deleted
        del_blocked = self.client.delete(f'/api/documents/{doc_id}/')
        self.assertEqual(del_blocked.status_code, status.HTTP_409_CONFLICT)

        # Screening status update & audit
        patch_res = self.client.patch(
            f"/api/screenings/{screening['id']}/",
            {'screening_status': ScreeningStatus.QUEUED},
            format='json',
        )
        self.assertEqual(patch_res.status_code, status.HTTP_200_OK)
        self.assertEqual(patch_res.data['data']['screening']['screening_status'], ScreeningStatus.QUEUED)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.SCREENING_STATUS_UPDATED).exists())

        # Case retrieval by list, UUID, and case_number
        cases_list = self.client.get(self.cases_url)
        self.assertEqual(cases_list.status_code, status.HTTP_200_OK)
        self.assertEqual(len(cases_list.data['data']['cases']), 1)

        case_by_number = self.client.get(f"/api/cases/{screening['case_number']}/")
        self.assertEqual(case_by_number.status_code, status.HTTP_200_OK)
        self.assertEqual(case_by_number.data['data']['case']['id'], screening['id'])

        # User B cannot access or screen User A's document or case
        self._auth_as(self.user_b)
        self.assertEqual(
            self.client.post(self.screenings_url, {'document_id': doc_id}, format='json').status_code,
            status.HTTP_403_FORBIDDEN,
        )
        self.assertEqual(
            self.client.get(f"/api/cases/{screening['case_number']}/").status_code,
            status.HTTP_403_FORBIDDEN,
        )
