"""Models for deterministic document validation findings."""

import uuid

from django.conf import settings
from django.db import models


class ValidationStatus(models.TextChoices):
    PASS = 'PASS', 'Pass'
    FAIL = 'FAIL', 'Fail'
    WARNING = 'WARNING', 'Warning'
    NEEDS_REVIEW = 'NEEDS_REVIEW', 'Needs Review'
    NOT_APPLICABLE = 'NOT_APPLICABLE', 'Not Applicable'


class ValidationSeverity(models.TextChoices):
    LOW = 'LOW', 'Low'
    MEDIUM = 'MEDIUM', 'Medium'
    HIGH = 'HIGH', 'High'


class DocumentValidationResult(models.Model):
    """Persisted validation rule finding for a processed document."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        'documents.Document',
        on_delete=models.CASCADE,
        related_name='validation_results',
    )
    ocr_result = models.ForeignKey(
        'ocr.OCRResult',
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name='validation_results',
    )
    screening = models.ForeignKey(
        'screenings.Screening',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='validation_results',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='validation_results',
    )
    version = models.PositiveIntegerField(default=1)
    rule_id = models.CharField(max_length=64, db_index=True)
    rule_label = models.CharField(max_length=120)
    validation_status = models.CharField(
        max_length=24,
        choices=ValidationStatus.choices,
        db_index=True,
    )
    severity = models.CharField(
        max_length=16,
        choices=ValidationSeverity.choices,
        default=ValidationSeverity.LOW,
    )
    explanation = models.TextField()
    related_field = models.CharField(max_length=64, blank=True, default='')
    evidence = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'document_validation_results'
        ordering = ['version', 'created_at']
        indexes = [
            models.Index(fields=['document', 'version']),
            models.Index(fields=['user', 'validation_status']),
        ]

    def __str__(self):
        return f'{self.rule_id}: {self.validation_status}'
