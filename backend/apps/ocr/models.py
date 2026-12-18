"""Models for OCR jobs, OCR page results, and extracted document fields."""

import uuid

from django.conf import settings
from django.db import models


class OCRJobStatus(models.TextChoices):
    PENDING = 'PENDING', 'Pending'
    PROCESSING = 'PROCESSING', 'Processing'
    COMPLETED = 'COMPLETED', 'Completed'
    FAILED = 'FAILED', 'Failed'


class ClassificationStatus(models.TextChoices):
    CLASSIFIED = 'CLASSIFIED', 'Classified'
    NEEDS_REVIEW = 'NEEDS_REVIEW', 'Needs Review'


class FieldExtractionStatus(models.TextChoices):
    EXTRACTED = 'EXTRACTED', 'Extracted'
    NOT_DETECTED = 'NOT_DETECTED', 'Not Detected'
    UNREADABLE = 'UNREADABLE', 'Unreadable'
    REQUIRES_REVIEW = 'REQUIRES_REVIEW', 'Requires Review'


class FieldValidationStatus(models.TextChoices):
    PENDING = 'PENDING', 'Pending'
    PASS = 'PASS', 'Pass'
    FAIL = 'FAIL', 'Fail'
    WARNING = 'WARNING', 'Warning'
    NEEDS_REVIEW = 'NEEDS_REVIEW', 'Needs Review'
    NOT_APPLICABLE = 'NOT_APPLICABLE', 'Not Applicable'


class OCRJob(models.Model):
    """Versioned OCR processing execution record for a private document."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        'documents.Document',
        on_delete=models.CASCADE,
        related_name='ocr_jobs',
    )
    screening = models.ForeignKey(
        'screenings.Screening',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ocr_jobs',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ocr_jobs',
    )
    version = models.PositiveIntegerField(default=1)
    status = models.CharField(
        max_length=20,
        choices=OCRJobStatus.choices,
        default=OCRJobStatus.PENDING,
        db_index=True,
    )
    engine_name = models.CharField(max_length=64, default='RapidOCR-PPOCRv4')
    engine_version = models.CharField(max_length=64, blank=True, default='')
    model_version = models.CharField(max_length=128, blank=True, default='')
    selected_backend = models.CharField(max_length=32, blank=True, default='auto')
    page_count = models.PositiveIntegerField(default=0)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'ocr_jobs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['document', 'version']),
            models.Index(fields=['user', 'status']),
        ]
        constraints = [
            models.UniqueConstraint(fields=['document', 'version'], name='unique_ocr_job_version_per_doc'),
        ]

    def __str__(self):
        return f'OCRJob v{self.version} ({self.status}) for {self.document_id}'


class OCRResult(models.Model):
    """Persisted OCR text, classification, and MRZ output for an OCRJob."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    job = models.OneToOneField(
        OCRJob,
        on_delete=models.CASCADE,
        related_name='result',
    )
    document = models.ForeignKey(
        'documents.Document',
        on_delete=models.CASCADE,
        related_name='ocr_results',
    )
    raw_text = models.TextField(blank=True, default='')
    pages_data = models.JSONField(default=list, blank=True)
    average_confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    field_extraction_confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    detected_language = models.CharField(max_length=16, blank=True, default='unknown', db_index=True)
    detected_language_name = models.CharField(max_length=64, blank=True, default='Unknown')
    detected_languages = models.JSONField(default=list, blank=True)
    detected_script = models.CharField(max_length=32, blank=True, default='UNKNOWN', db_index=True)
    detected_scripts = models.JSONField(default=list, blank=True)
    language_confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    is_mixed_language = models.BooleanField(default=False)
    is_rtl = models.BooleanField(default=False)
    language_details = models.JSONField(default=dict, blank=True)
    detected_document_type = models.CharField(max_length=32, default='OTHER')
    document_subtype = models.CharField(max_length=64, blank=True, default='', db_index=True)
    classification_confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    classification_status = models.CharField(
        max_length=24,
        choices=ClassificationStatus.choices,
        default=ClassificationStatus.NEEDS_REVIEW,
    )
    mrz_detected = models.BooleanField(default=False)
    mrz_data = models.JSONField(default=dict, blank=True)
    processed_image_paths = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'ocr_results'
        ordering = ['-created_at']

    def __str__(self):
        return f'OCRResult for job {self.job_id}'


class ExtractedField(models.Model):
    """Structured identity field extracted from OCR text or MRZ."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ocr_result = models.ForeignKey(
        OCRResult,
        on_delete=models.CASCADE,
        related_name='fields',
    )
    field_name = models.CharField(max_length=64, db_index=True)
    field_label = models.CharField(max_length=120)
    extracted_value = models.TextField(blank=True, default='')
    normalized_value = models.TextField(blank=True, default='')
    transliterated_value = models.TextField(blank=True, default='')
    translated_value = models.TextField(blank=True, default='')
    source_language = models.CharField(max_length=16, blank=True, default='')
    confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    field_confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    source_page = models.PositiveIntegerField(default=1)
    bounding_box = models.JSONField(null=True, blank=True)
    extraction_status = models.CharField(
        max_length=24,
        choices=FieldExtractionStatus.choices,
        default=FieldExtractionStatus.NOT_DETECTED,
    )
    validation_status = models.CharField(
        max_length=24,
        choices=FieldValidationStatus.choices,
        default=FieldValidationStatus.PENDING,
    )
    is_manually_edited = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'extracted_document_fields'
        ordering = ['source_page', 'created_at']
        indexes = [
            models.Index(fields=['ocr_result', 'field_name']),
        ]

    def __str__(self):
        return f'{self.field_name}: {self.extraction_status}'
