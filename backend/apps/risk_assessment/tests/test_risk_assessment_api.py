"""Comprehensive tests for Phase 6 Risk Assessment engine, APIs, privacy, and safeguards."""

from decimal import Decimal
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
from apps.ocr.models import (
    ClassificationStatus,
    ExtractedField,
    FieldExtractionStatus,
    OCRJob,
    OCRJobStatus,
    OCRResult,
)
from apps.risk_assessment.models import AssessmentStatus, RiskAssessment, RiskAssessmentFinding, RiskClassification
from apps.screenings.models import Screening
from apps.validation.models import DocumentValidationResult, ValidationSeverity, ValidationStatus

User = get_user_model()


class RiskAssessmentAPITests(APITestCase):
    def setUp(self):
        self.user_a = User.objects.create_user(
            email='risk.a@verishield.gov',
            full_name='Risk Officer A',
            password='StrongPassword!2026',
        )
        self.user_b = User.objects.create_user(
            email='risk.b@verishield.gov',
            full_name='Risk Officer B',
            password='StrongPassword!2026',
        )
        self.client.force_authenticate(user=self.user_a)
        self.doc = Document.objects.create(
            user=self.user_a,
            document_type=DocumentType.PASSPORT,
            original_filename='synthetic_passport.pdf',
            stored_filename='synthetic_passport_priv.pdf',
            file_path='documents/synthetic_passport_priv.pdf',
            file_size=2048,
            mime_type='application/pdf',
        )
        self.screening = Screening.objects.create(user=self.user_a, document=self.doc)

    def _add_ocr(self, *, avg_conf=94.0, doc_type=DocumentType.PASSPORT, cls_status=ClassificationStatus.CLASSIFIED, failed=False, missing_fields=()):
        job = OCRJob.objects.create(
            document=self.doc,
            screening=self.screening,
            user=self.user_a,
            version=(OCRJob.objects.filter(document=self.doc).count() + 1),
            status=OCRJobStatus.FAILED if failed else OCRJobStatus.COMPLETED,
            error_message='OCR failed' if failed else '',
        )
        if failed:
            return None
        ocr = OCRResult.objects.create(
            job=job,
            document=self.doc,
            average_confidence=Decimal(str(avg_conf)),
            detected_document_type=doc_type,
            classification_status=cls_status,
            classification_confidence=Decimal('95.0'),
        )
        for fname in ('full_name', 'document_number', 'date_of_birth', 'expiry_date'):
            if fname in missing_fields:
                continue
            ExtractedField.objects.create(
                ocr_result=ocr,
                field_name=fname,
                field_label=fname,
                extracted_value='SYNTHETIC_VALUE',
                extraction_status=FieldExtractionStatus.EXTRACTED,
            )
        return ocr

    def _add_validation(self, rules):
        ver = (DocumentValidationResult.objects.filter(document=self.doc).count() // 10) + 1
        created = []
        for rule_id, label, vstatus, sev, expl in rules:
            created.append(
                DocumentValidationResult.objects.create(
                    document=self.doc,
                    screening=self.screening,
                    user=self.user_a,
                    version=ver,
                    rule_id=rule_id,
                    rule_label=label,
                    validation_status=vstatus,
                    severity=sev,
                    explanation=expl,
                )
            )
        return created

    def _add_forensics(self, *, findings=(), phys_damage=False, ai_assessment=None, fa_status=ForensicAnalysisStatus.NO_ANOMALY_DETECTED):
        fa = ForensicAnalysis.objects.create(
            document=self.doc,
            screening=self.screening,
            user=self.user_a,
            version=(ForensicAnalysis.objects.filter(document=self.doc).count() + 1),
            status=fa_status,
            summary={'physical_damage': {'has_physical_damage': phys_damage}},
        )
        for dtype, fstatus, fsev, title, desc in findings:
            ForensicFinding.objects.create(
                analysis=fa,
                detection_type=dtype,
                status=fstatus,
                severity=fsev,
                title=title,
                description=desc,
            )
        if ai_assessment is not None:
            AIForensicAnalysis.objects.create(
                document=self.doc,
                screening=self.screening,
                user=self.user_a,
                version=(AIForensicAnalysis.objects.filter(document=self.doc).count() + 1),
                page_num=1,
                model_name='trufor',
                model_version='v1.0-cvpr2023',
                status=AIForensicStatus.COMPLETED,
                assessment=ai_assessment,
                manipulation_score=Decimal('0.84000'),
                raw_metadata={'physical_damage': {'has_physical_damage': phys_damage}},
            )
        return fa

    def _add_face(self, *, sim=0.88, calibrated=True, liveness=LivenessStatus.LIVE_EVIDENCE, doc_usable=True, selfie_usable=True, capture='camera', failed=False):
        return FaceVerification.objects.create(
            screening=self.screening,
            document=self.doc,
            user=self.user_a,
            version=(FaceVerification.objects.filter(screening=self.screening).count() + 1),
            capture_source=capture,
            consent_given=True,
            verification_status=FaceVerificationStatus.PROCESSING_FAILED if failed else (FaceVerificationStatus.MATCH if calibrated and sim and sim >= 0.363 else FaceVerificationStatus.INCONCLUSIVE),
            model_name='face_recognition_sface_2021dec',
            similarity_score=None if sim is None else Decimal(str(sim)),
            threshold_calibrated=calibrated,
            liveness_status=liveness,
            document_quality={'usable': doc_usable, 'quality_tier': 'GOOD' if doc_usable else 'UNUSABLE', 'overall_status': 'GOOD' if doc_usable else 'UNUSABLE', 'metrics': {'face_width': 120 if doc_usable else 18, 'face_height': 140 if doc_usable else 20}},
            selfie_quality={'usable': selfie_usable, 'quality_tier': 'GOOD' if selfie_usable else 'UNUSABLE', 'overall_status': 'GOOD' if selfie_usable else 'UNUSABLE', 'metrics': {'face_width': 180 if selfie_usable else 18, 'face_height': 200 if selfie_usable else 20}},
        )

    def test_insufficient_evidence_never_assigned_low_risk_zero(self):
        res = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        data = res.data['data']['assessment']
        self.assertIsNone(data['risk_index'])
        self.assertEqual(data['risk_classification'], RiskClassification.INSUFFICIENT_EVIDENCE)
        self.assertEqual(data['assessment_status'], AssessmentStatus.INSUFFICIENT_EVIDENCE)
        self.assertEqual(data['evidence_coverage'], 0.0)
        self.assertIn('INSUFFICIENT EVIDENCE', data['recommendation'])

    def test_all_modules_clean_produces_complete_low_risk(self):
        self._add_ocr()
        self._add_validation([
            ('REQ_FIELDS_CHECK', 'Mandatory', ValidationStatus.PASS, ValidationSeverity.LOW, 'All ok'),
            ('DATE_EXPIRY_CHECK', 'Expiry', ValidationStatus.PASS, ValidationSeverity.LOW, 'Valid'),
            ('MRZ_STRUCTURE_CHECK', 'MRZ', ValidationStatus.PASS, ValidationSeverity.LOW, 'Valid'),
        ])
        self._add_forensics(ai_assessment=AIForensicAssessment.NO_ANOMALY_DETECTED)
        self._add_face(sim=0.88, calibrated=True, liveness=LivenessStatus.LIVE_EVIDENCE, capture='camera')

        res = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        a = res.data['data']['assessment']
        self.assertEqual(a['assessment_status'], AssessmentStatus.COMPLETE)
        self.assertEqual(a['evidence_coverage'], 100.0)
        self.assertEqual(a['risk_index'], 0.0)
        self.assertEqual(a['risk_classification'], RiskClassification.LOW)
        self.assertEqual(a['recommendation'], 'STANDARD REVIEW')
        self.assertEqual(len(a['findings']), 0)
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.RISK_ASSESSMENT_CALCULATED, entity_id=a['id']).exists())

    def test_expired_mrz_mismatch_and_strong_forensic_findings_elevate_risk(self):
        self._add_ocr(doc_type=DocumentType.VISA)  # Classification conflict (PASSPORT vs VISA)
        self._add_validation([
            ('DATE_EXPIRY_CHECK', 'Expiry', ValidationStatus.FAIL, ValidationSeverity.HIGH, 'Expired'),
            ('MRZ_STRUCTURE_CHECK', 'MRZ', ValidationStatus.FAIL, ValidationSeverity.HIGH, 'Check digit failed'),
            ('CROSS_FIELD_MRZ_NAME', 'Name', ValidationStatus.FAIL, ValidationSeverity.HIGH, 'Mismatch'),
        ])
        self._add_forensics(
            findings=[
                (ForensicDetectionType.COPY_MOVE, ForensicFindingStatus.POTENTIAL_ANOMALY, ForensicSeverity.HIGH, 'Copy-move anomaly', 'Duplicated region'),
                (ForensicDetectionType.TEXT_REGION, ForensicFindingStatus.POTENTIAL_ANOMALY, ForensicSeverity.HIGH, 'Text region anomaly', 'Altered text'),
                (ForensicDetectionType.METADATA, ForensicFindingStatus.NEEDS_REVIEW, ForensicSeverity.LOW, 'Missing metadata', 'Stripped'),
            ],
            ai_assessment=AIForensicAssessment.POTENTIAL_ANOMALY,
            fa_status=ForensicAnalysisStatus.POTENTIAL_ANOMALY,
        )
        self._add_face(sim=0.12, calibrated=True, liveness=LivenessStatus.LIVE_EVIDENCE, capture='camera')

        res = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        a = res.data['data']['assessment']
        self.assertEqual(a['assessment_status'], AssessmentStatus.COMPLETE)
        self.assertIn(a['risk_classification'], (RiskClassification.HIGH, RiskClassification.CRITICAL))
        self.assertGreaterEqual(a['risk_index'], 55.0)
        self.assertEqual(a['recommendation'], 'SECONDARY INSPECTION REQUIRED')
        # Missing metadata MUST NOT add a positive risk finding
        self.assertFalse(any('Missing metadata' in f['title'] for f in a['findings']))

    def test_low_numerical_risk_with_uncalibrated_trufor_triggers_forensic_review_required(self):
        self._add_ocr()
        self._add_validation([
            ('REQ_FIELDS_CHECK', 'Mandatory', ValidationStatus.PASS, ValidationSeverity.LOW, 'All ok'),
        ])
        # Uncalibrated TruFor POTENTIAL_ANOMALY with clean traditional forensics
        self._add_forensics(phys_damage=False, ai_assessment=AIForensicAssessment.POTENTIAL_ANOMALY)
        self._add_face(sim=0.91, calibrated=True, liveness=LivenessStatus.LIVE_EVIDENCE, capture='camera')

        res = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        a = res.data['data']['assessment']
        # Raw weighted: 24 * 0.35 = 8.4/100 (LOW numerical category)
        self.assertEqual(a['risk_classification'], RiskClassification.LOW)
        self.assertLess(a['risk_index'], 20.0)
        # MUST NOT inflate uncalibrated TruFor alone to HIGH severity
        ai_findings = [f for f in a['findings'] if f['source_module'] == 'FORENSICS']
        self.assertEqual(len(ai_findings), 1)
        self.assertEqual(ai_findings[0]['severity'], 'MEDIUM')
        self.assertFalse(ai_findings[0]['metadata']['calibrated'])
        # Recommendation MUST decouple from LOW numerical risk and trigger mandatory forensic review!
        self.assertEqual(a['recommendation'], 'FORENSIC REVIEW REQUIRED')
        self.assertTrue(len(a['evidence_summary']['recommendation_triggers']) >= 1)

    def test_biometric_check_level_coverage_below_100_for_static_liveness(self):
        self._add_ocr()
        self._add_validation([('REQ_FIELDS_CHECK', 'Mandatory', ValidationStatus.PASS, ValidationSeverity.LOW, 'Ok')])
        self._add_forensics(ai_assessment=AIForensicAssessment.NO_ANOMALY_DETECTED)
        self._add_face(sim=0.9318, calibrated=True, liveness=LivenessStatus.LIVENESS_NOT_VERIFIED, capture='upload')

        res = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        a = res.data['data']['assessment']
        # Biometrics 20% * 0.70 = 14%; total coverage = 25 + 20 + 35 + 14 = 94.0%
        self.assertAlmostEqual(a['evidence_coverage'], 94.0, places=2)
        self.assertEqual(a['evidence_summary']['coverage_numerator'], 0.94)
        self.assertEqual(a['evidence_summary']['coverage_denominator'], 1.0)
        self.assertTrue(len(a['evidence_summary']['coverage_why_partial']) >= 1)
        bmap = {c['component']: c for c in a['component_breakdown']}
        checks = bmap['BIOMETRICS']['check_breakdown']
        self.assertEqual(len(checks), 6)
        cmap = {ch['check']: ch['status'] for ch in checks}
        self.assertEqual(cmap['liveness_verification'], 'NOT_VERIFIED')
        self.assertEqual(cmap['similarity_comparison'], 'COMPLETED')

    def test_physical_damage_and_static_liveness_and_uncalibrated_bio_do_not_penalize_as_fraud(self):
        self._add_ocr()
        self._add_validation([
            ('REQ_FIELDS_CHECK', 'Mandatory', ValidationStatus.PASS, ValidationSeverity.LOW, 'All ok'),
        ])
        self._add_forensics(phys_damage=True, ai_assessment=AIForensicAssessment.NO_ANOMALY_DETECTED)
        self._add_face(sim=0.91, calibrated=False, liveness=LivenessStatus.LIVENESS_NOT_VERIFIED, capture='upload')

        res = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        a = res.data['data']['assessment']
        self.assertEqual(a['assessment_status'], AssessmentStatus.PARTIAL_ASSESSMENT)
        self.assertEqual(a['risk_index'], 0.0)
        self.assertLess(a['evidence_coverage'], 100.0)
        self.assertEqual(len(a['findings']), 0)
        # Verify honest limitations recorded
        all_lims = ' '.join(lim for c in a['component_breakdown'] for lim in c['limitations'])
        self.assertIn('Physical damage', all_lims)
        self.assertIn('uncalibrated', all_lims.lower())
        self.assertIn('not treated as spoofing', all_lims.lower())

    def test_partial_assessment_coverage_and_normalization_and_processing_failure(self):
        # Only Validation (25%) and OCR (20%) completed; Forensics missing; Biometrics failed
        self._add_ocr(avg_conf=52.0)  # low OCR quality = +10 on OCR component
        self._add_validation([
            ('DATE_EXPIRY_CHECK', 'Expiry', ValidationStatus.FAIL, ValidationSeverity.HIGH, 'Expired'),  # +35 on Validation
        ])
        self._add_face(sim=None, failed=True)

        res = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        a = res.data['data']['assessment']
        self.assertEqual(a['assessment_status'], AssessmentStatus.PARTIAL_ASSESSMENT)
        # Validation fully evaluated (25%) + OCR partial low-confidence (20% * 0.70 = 14%) = 39.0%
        self.assertAlmostEqual(a['evidence_coverage'], 39.0, places=2)
        # Normalized: (35 * 0.25 + 10 * 0.20) / 0.45 = 10.75 / 0.45 = 23.89
        self.assertAlmostEqual(a['risk_index'], 23.89, places=1)
        self.assertEqual(a['risk_classification'], RiskClassification.MODERATE)
        bmap = {c['component']: c for c in a['component_breakdown']}
        self.assertEqual(bmap['FORENSICS']['evidence_status'], 'NOT_RUN')
        self.assertEqual(bmap['BIOMETRICS']['evidence_status'], 'PROCESSING_FAILED')

    def test_missing_facial_evidence_excluded_from_denominator(self):
        self._add_ocr()
        self._add_validation([('REQ_FIELDS_CHECK', 'Mandatory', ValidationStatus.PASS, ValidationSeverity.LOW, 'Ok')])
        self._add_face(sim=None, doc_usable=False)
        res = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        a = res.data['data']['assessment']
        bmap = {c['component']: c for c in a['component_breakdown']}
        self.assertEqual(bmap['BIOMETRICS']['evidence_status'], 'INSUFFICIENT_EVIDENCE')
        self.assertFalse(bmap['BIOMETRICS']['eligible'])
        self.assertAlmostEqual(a['evidence_coverage'], 45.0, places=2)

    def test_version_history_review_persistence_audit_and_access_control(self):
        self._add_ocr()
        r1 = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        r2 = self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/')
        self.assertEqual(r1.data['data']['assessment']['version'], 1)
        self.assertEqual(r2.data['data']['assessment']['version'], 2)
        aid = r2.data['data']['assessment']['id']
        orig_index = r2.data['data']['assessment']['risk_index']

        # Blank notes MUST fail validation (400)
        bad_rev = self.client.post(f'/api/risk-assessment/{aid}/review/', {'decision': 'APPROVED', 'notes': '   '}, format='json')
        self.assertEqual(bad_rev.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid officer decision persists identity & never mutates risk_index
        ok_rev = self.client.post(
            f'/api/risk-assessment/{aid}/review/',
            {'decision': 'ESCALATED', 'notes': 'Requesting secondary inspection.'},
            format='json',
        )
        self.assertEqual(ok_rev.status_code, status.HTTP_200_OK)
        ra = ok_rev.data['data']['assessment']
        self.assertEqual(ra['officer_review_decision'], 'ESCALATED')
        self.assertEqual(ra['reviewed_by_email'], self.user_a.email)
        self.assertEqual(ra['risk_index'], orig_index)
        self.assertIsNotNone(ra['reviewed_at'])
        self.assertTrue(AuditLog.objects.filter(event_type=AuditEventType.RISK_ASSESSMENT_REVIEWED, entity_id=aid).exists())

        # Detail, breakdown, findings, and latest history endpoints
        self.assertEqual(self.client.get(f'/api/risk-assessment/{aid}/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(f'/api/risk-assessment/{aid}/breakdown/').status_code, status.HTTP_200_OK)
        self.assertEqual(self.client.get(f'/api/risk-assessment/{aid}/findings/').status_code, status.HTTP_200_OK)
        hist = self.client.get(f'/api/risk-assessment/screenings/{self.screening.id}/').data['data']['history']
        self.assertEqual(len(hist), 2)

        # Duplicate finding prevention constraint check
        self.assertEqual(RiskAssessmentFinding.objects.filter(assessment_id=aid).count(), len(ra['findings']))

        # Ownership & auth enforcement
        self.client.force_authenticate(user=self.user_b)
        self.assertEqual(self.client.get(f'/api/risk-assessment/{aid}/').status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(self.client.post(f'/api/risk-assessment/{aid}/review/', {'decision': 'APPROVED', 'notes': 'No'}, format='json').status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(f'/api/risk-assessment/{aid}/').status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.client.post(f'/api/risk-assessment/screenings/{self.screening.id}/calculate/').status_code, status.HTTP_401_UNAUTHORIZED)
