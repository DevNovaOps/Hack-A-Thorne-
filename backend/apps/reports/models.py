"""Lightweight report generation/export metadata (never persists PII or full PDF blobs permanently)."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class ReportFormat(models.TextChoices):
    PDF = 'PDF', 'PDF Document'
    JSON = 'JSON', 'JSON Export'


def generate_report_id() -> str:
    stamp = timezone.now().strftime('%Y%m%d')
    suffix = uuid.uuid4().hex[:6].upper()
    return f'VSR-{stamp}-{suffix}'


class ScreeningReportRecord(models.Model):
    """Traceable record of every generated/exported screening report tied to an exact assessment version."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    report_id = models.CharField(max_length=40, unique=True, default=generate_report_id, db_index=True)
    screening = models.ForeignKey(
        'screenings.Screening',
        on_delete=models.CASCADE,
        related_name='report_records',
    )
    document = models.ForeignKey(
        'documents.Document',
        on_delete=models.CASCADE,
        related_name='report_records',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='report_records',
    )
    risk_assessment = models.ForeignKey(
        'risk_assessment.RiskAssessment',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='report_records',
    )
    version = models.PositiveIntegerField(default=1)
    report_format = models.CharField(max_length=8, choices=ReportFormat.choices, db_index=True)
    risk_assessment_version = models.PositiveIntegerField(null=True, blank=True)
    risk_index = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    risk_classification = models.CharField(max_length=32, blank=True, default='INSUFFICIENT_EVIDENCE')
    assessment_status = models.CharField(max_length=32, blank=True, default='INSUFFICIENT_EVIDENCE')
    evidence_coverage = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    scoring_version = models.CharField(max_length=64, blank=True, default='')
    pdf_sha256 = models.CharField(max_length=64, blank=True, default='', db_index=True)
    source_updated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'screening_report_records'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['screening', 'version']),
            models.Index(fields=['user', 'created_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['screening', 'version'],
                name='unique_report_version_per_screening',
            ),
        ]

    def __str__(self):
        return f'{self.report_id} ({self.report_format} v{self.version})'
