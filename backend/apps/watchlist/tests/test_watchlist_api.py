"""Regression tests for Watchlist CRUD, identifier privacy, search/filtering, and screening cross-checks."""

import json
import sys
from decimal import Decimal
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from apps.audit.models import AuditEventType, AuditLog
from apps.documents.models import Document, DocumentType
from apps.ocr.models import ClassificationStatus, ExtractedField, FieldExtractionStatus, OCRJob, OCRJobStatus, OCRResult
from apps.screenings.models import Screening
from apps.watchlist.models import WatchlistEntry, WatchlistMatch, WatchlistMatchType, WatchlistStatus

User = get_user_model()


class WatchlistAPITests(APITestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(email='wl.a@verishield.gov', full_name='WL Officer A', password='StrongPassword!2026')
        self.user_b = User.objects.create_user(email='wl.b@verishield.gov', full_name='WL Officer B', password='StrongPassword!2026')
        self.client.force_authenticate(user=self.user_a)

        self.doc = Document.objects.create(
            user=self.user_a,
            document_type=DocumentType.PASSPORT,
            document_number='AB123456',
            original_filename='synthetic.pdf',
            stored_filename='synthetic_wl.pdf',
            file_path='documents/synthetic_wl.pdf',
            file_size=1024,
            mime_type='application/pdf',
        )
        self.screening = Screening.objects.create(user=self.user_a, document=self.doc)
        job = OCRJob.objects.create(document=self.doc, screening=self.screening, user=self.user_a, status=OCRJobStatus.COMPLETED)
        ocr = OCRResult.objects.create(
            job=job,
            document=self.doc,
            detected_document_type=DocumentType.PASSPORT,
            classification_status=ClassificationStatus.CLASSIFIED,
            average_confidence=Decimal('95.0'),
        )
        ExtractedField.objects.create(
            ocr_result=ocr, field_name='full_name', field_label='Full Name',
            extracted_value='SYNTHETIC TRAVELER', extraction_status=FieldExtractionStatus.EXTRACTED,
        )
        ExtractedField.objects.create(
            ocr_result=ocr, field_name='passport_number', field_label='Passport Number',
            extracted_value='AB123456', extraction_status=FieldExtractionStatus.EXTRACTED,
        )

    def test_empty_watchlist_returns_no_dummy_entries(self):
        res = self.client.get('/api/watchlist/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['data']['entries'], [])
        self.assertEqual(res.data['data']['pagination']['total'], 0)

    def test_watchlist_crud_masking_search_filter_and_audit(self):
        # Create alert with raw doc number -> MUST be masked & never returned raw!
        create_res = self.client.post('/api/watchlist/', {
            'subject_name': 'John Example',
            'document_number': 'AB123456',
            'document_type': 'PASSPORT',
            'severity': 'CRITICAL',
            'reason': 'Synthetic test bulletin',
            'supporting_reference': 'BUL-2026-01',
        }, format='json')
        self.assertEqual(create_res.status_code, status.HTTP_201_CREATED)
        entry = create_res.data['data']['entry']
        self.assertEqual(entry['document_number_masked'], '••••3456')
        self.assertNotIn('AB123456', json.dumps(entry))
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.WATCHLIST_ENTRY_CREATED, entity_id=entry['id']).exists())

        # Create a second medium inactive entry
        self.client.post('/api/watchlist/', {
            'subject_name': 'Jane Sample',
            'document_number': 'ZX999888',
            'severity': 'MEDIUM',
            'status': 'INACTIVE',
            'reason': 'Secondary alert',
        }, format='json')

        # Search + filter
        self.assertEqual(len(self.client.get('/api/watchlist/?q=JOHN').data['data']['entries']), 1)
        self.assertEqual(len(self.client.get('/api/watchlist/?severity=CRITICAL').data['data']['entries']), 1)
        self.assertEqual(len(self.client.get('/api/watchlist/?status=INACTIVE').data['data']['entries']), 1)
        self.assertEqual(len(self.client.get(f"/api/watchlist/?q={entry['watchlist_id']}").data['data']['entries']), 1)

        # Edit + Deactivate + Archive
        upd_res = self.client.patch(f"/api/watchlist/{entry['id']}/", {'reason': 'Updated bulletin reason'}, format='json')
        self.assertEqual(upd_res.status_code, status.HTTP_200_OK)
        self.assertEqual(upd_res.data['data']['entry']['reason'], 'Updated bulletin reason')

        st_res = self.client.post(f"/api/watchlist/{entry['id']}/status/", {'status': 'ARCHIVED'}, format='json')
        self.assertEqual(st_res.status_code, status.HTTP_200_OK)
        self.assertEqual(st_res.data['data']['entry']['status'], WatchlistStatus.ARCHIVED)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.WATCHLIST_ENTRY_STATUS_CHANGED).exists())

        # Cross-user 403 & unauth 401
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.get(f"/api/watchlist/{entry['id']}/").status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.get('/api/watchlist/').data['data']['entries'], [])
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get('/api/watchlist/').status_code, status.HTTP_401_UNAUTHORIZED)

    def test_screening_watchlist_exact_and_approximate_matching_and_review(self):
        # Active exact document identifier match
        self.client.post('/api/watchlist/', {
            'subject_name': 'UNRELATED NAME',
            'document_number': 'AB123456',
            'severity': 'HIGH',
            'reason': 'Exact ID match test',
        }, format='json')
        # Active approximate name match (different doc number)
        self.client.post('/api/watchlist/', {
            'subject_name': 'SYNTHETIC TRAVELLER',
            'document_number': 'QQ777666',
            'severity': 'MEDIUM',
            'reason': 'Approximate name match test',
        }, format='json')
        # Inactive exact match MUST be ignored!
        self.client.post('/api/watchlist/', {
            'subject_name': 'INACTIVE HIT',
            'document_number': 'AB123456',
            'severity': 'CRITICAL',
            'status': 'INACTIVE',
            'reason': 'Should not match',
        }, format='json')

        chk = self.client.post(f'/api/watchlist/check-screening/{self.screening.id}/')
        self.assertEqual(chk.status_code, status.HTTP_200_OK)
        matches = chk.data['data']['matches']
        self.assertEqual(len(matches), 2)
        mtypes = {m['match_type'] for m in matches}
        self.assertIn(WatchlistMatchType.EXACT_IDENTIFIER_MATCH, mtypes)
        self.assertIn(WatchlistMatchType.APPROXIMATE_NAME_MATCH, mtypes)
        approx = next(m for m in matches if m['match_type'] == WatchlistMatchType.APPROXIMATE_NAME_MATCH)
        self.assertIn('does NOT establish', approx['explanation'])

        # Officer review of match
        rev = self.client.post(
            f"/api/watchlist/matches/{approx['id']}/review/",
            {'review_status': 'DISMISSED', 'notes': 'Verified different date of birth.'},
            format='json',
        )
        self.assertEqual(rev.status_code, status.HTTP_200_OK)
        self.assertEqual(rev.data['data']['match']['review_status'], 'DISMISSED')
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.WATCHLIST_MATCH_REVIEWED).exists())
