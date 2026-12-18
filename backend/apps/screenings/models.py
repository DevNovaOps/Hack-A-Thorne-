"""Screening case models for VeriShield AI Phase 2."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class ScreeningStatus(models.TextChoices):
    """Workflow status of a document screening case."""

    PENDING = 'PENDING', 'Pending'
    QUEUED = 'QUEUED', 'Queued'
    PROCESSING = 'PROCESSING', 'Processing'
    COMPLETED = 'COMPLETED', 'Completed'
    FAILED = 'FAILED', 'Failed'


def generate_case_number() -> str:
    """Generate a unique human-readable screening case identifier."""
    stamp = timezone.now().strftime('%Y%m%d')
    suffix = uuid.uuid4().hex[:6].upper()
    return f'SCR-{stamp}-{suffix}'


class Screening(models.Model):
    """Screening case linking an authenticated officer and a private uploaded document."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    case_number = models.CharField(max_length=40, unique=True, default=generate_case_number, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='screenings',
    )
    document = models.ForeignKey(
        'documents.Document',
        on_delete=models.PROTECT,
        related_name='screenings',
    )
    screening_type = models.CharField(max_length=120, blank=True, default='Identity & Document Screening')
    remarks = models.TextField(blank=True, default='')
    screening_status = models.CharField(
        max_length=24,
        choices=ScreeningStatus.choices,
        default=ScreeningStatus.PENDING,
        db_index=True,
    )
    risk_score = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'screenings'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['user', 'screening_status']),
            models.Index(fields=['document', 'screening_status']),
        ]

    def __str__(self):
        return f'{self.case_number} ({self.screening_status})'
