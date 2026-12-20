"""Database models for Phase 6 explainable, versioned composite risk assessment."""

import uuid

from django.conf import settings
from django.db import models


class RiskClassification(models.TextChoices):
    LOW = 'LOW', 'Low'
    MODERATE = 'MODERATE', 'Moderate'
    HIGH = 'HIGH', 'High'
    CRITICAL = 'CRITICAL', 'Critical'
    INSUFFICIENT_EVIDENCE = 'INSUFFICIENT_EVIDENCE', 'Insufficient Evidence'


class AssessmentStatus(models.TextChoices):
    COMPLETE = 'COMPLETE', 'Complete'
    PARTIAL_ASSESSMENT = 'PARTIAL_ASSESSMENT', 'Partial Assessment'
    INSUFFICIENT_EVIDENCE = 'INSUFFICIENT_EVIDENCE', 'Insufficient Evidence'


class OfficerRiskDecision(models.TextChoices):
    PENDING = 'PENDING', 'Pending Review'
    APPROVED = 'APPROVED', 'Approved'
    ESCALATED = 'ESCALATED', 'Escalated'
    REJECTED = 'REJECTED', 'Rejected'


class RiskFindingSource(models.TextChoices):
    VALIDATION = 'VALIDATION', 'Document Validation'
    OCR = 'OCR', 'OCR & Identity Consistency'
    FORENSICS = 'FORENSICS', 'Forensic Tampering Analysis'
    BIOMETRICS = 'BIOMETRICS', 'Biometric Verification'


class RiskFindingSeverity(models.TextChoices):
    INFO = 'INFO', 'Info'
    LOW = 'LOW', 'Low'
    MEDIUM = 'MEDIUM', 'Medium'
    HIGH = 'HIGH', 'High'
    CRITICAL = 'CRITICAL', 'Critical'


class RiskAssessment(models.Model):
    """Immutable, versioned composite risk index derived strictly from persisted module evidence."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    screening = models.ForeignKey(
        'screenings.Screening',
        on_delete=models.CASCADE,
        related_name='risk_assessments',
    )
    document = models.ForeignKey(
        'documents.Document',
        on_delete=models.CASCADE,
        related_name='risk_assessments',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='risk_assessments',
    )
    version = models.PositiveIntegerField(default=1)
    # Null when no eligible evidence exists — never manufacture a 0 score from missing data
    risk_index = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    risk_classification = models.CharField(
        max_length=32,
        choices=RiskClassification.choices,
        default=RiskClassification.INSUFFICIENT_EVIDENCE,
        db_index=True,
    )
    assessment_status = models.CharField(
        max_length=32,
        choices=AssessmentStatus.choices,
        default=AssessmentStatus.INSUFFICIENT_EVIDENCE,
        db_index=True,
    )
    evidence_coverage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    scoring_version = models.CharField(max_length=64, db_index=True)
    component_breakdown = models.JSONField(default=list, blank=True)
    evidence_summary = models.JSONField(default=dict, blank=True)
    source_references = models.JSONField(default=dict, blank=True)
    explanation = models.TextField(blank=True, default='')
    recommendation = models.CharField(max_length=64, blank=True, default='')
    recommendation_explanation = models.TextField(blank=True, default='')
    disclaimer = models.TextField(blank=True, default='')

    # Human officer administrative decision — NEVER mutates risk_index or original module outputs
    officer_review_decision = models.CharField(
        max_length=24,
        choices=OfficerRiskDecision.choices,
        default=OfficerRiskDecision.PENDING,
        db_index=True,
    )
    officer_review_notes = models.TextField(blank=True, default='')
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_risk_assessments',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'risk_assessments'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['screening', 'version']),
            models.Index(fields=['user', 'risk_classification']),
            models.Index(fields=['document', 'created_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['screening', 'version'],
                name='unique_risk_assessment_version_per_screening',
            ),
        ]

    def __str__(self):
        return f'RiskAssessment v{self.version} ({self.risk_classification}: {self.risk_index}) for {self.screening_id}'


class RiskAssessmentFinding(models.Model):
    """Deduplicated risk contribution tied back to its originating module evidence."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    assessment = models.ForeignKey(
        RiskAssessment,
        on_delete=models.CASCADE,
        related_name='findings',
    )
    dedup_key = models.CharField(max_length=128)
    source_module = models.CharField(max_length=24, choices=RiskFindingSource.choices, db_index=True)
    source_record_id = models.CharField(max_length=64, blank=True, default='')
    source_route = models.CharField(max_length=128, blank=True, default='')
    title = models.CharField(max_length=180)
    severity = models.CharField(
        max_length=16,
        choices=RiskFindingSeverity.choices,
        default=RiskFindingSeverity.INFO,
        db_index=True,
    )
    risk_contribution = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    explanation = models.TextField()
    evidence_reference = models.CharField(max_length=255, blank=True, default='')
    review_recommendation = models.CharField(max_length=180, blank=True, default='')
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'risk_assessment_findings'
        ordering = ['-risk_contribution', 'source_module', 'created_at']
        indexes = [
            models.Index(fields=['assessment', 'source_module']),
            models.Index(fields=['assessment', 'severity']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['assessment', 'dedup_key'],
                name='unique_risk_finding_dedup_key_per_assessment',
            ),
        ]

    def __str__(self):
        return f'{self.source_module}: {self.title} (+{self.risk_contribution})'
