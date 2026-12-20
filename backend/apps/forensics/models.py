"""Database models for document tampering detection and forensic analysis."""

import uuid

from django.conf import settings
from django.db import models


class ForensicAnalysisStatus(models.TextChoices):
    PENDING = 'PENDING', 'Pending'
    PROCESSING = 'PROCESSING', 'Processing'
    NO_ANOMALY_DETECTED = 'NO_ANOMALY_DETECTED', 'No Anomaly Detected'
    POTENTIAL_ANOMALY = 'POTENTIAL_ANOMALY', 'Potential Anomaly'
    NEEDS_REVIEW = 'NEEDS_REVIEW', 'Needs Review'
    ANALYSIS_FAILED = 'ANALYSIS_FAILED', 'Analysis Failed'


class ForensicDetectionType(models.TextChoices):
    ELA = 'ELA', 'Error Level Analysis'
    METADATA = 'METADATA', 'Metadata Inspection'
    COPY_MOVE = 'COPY_MOVE', 'Copy-Move Detection'
    IMAGE_INTEGRITY = 'IMAGE_INTEGRITY', 'Image Integrity Analysis'
    TEXT_REGION = 'TEXT_REGION', 'Text Region Analysis'
    PORTRAIT = 'PORTRAIT', 'Portrait Region Analysis'
    STAMP_SIGNATURE = 'STAMP_SIGNATURE', 'Stamp & Signature Analysis'


class ForensicFindingStatus(models.TextChoices):
    NO_ANOMALY_DETECTED = 'NO_ANOMALY_DETECTED', 'No Anomaly Detected'
    POTENTIAL_ANOMALY = 'POTENTIAL_ANOMALY', 'Potential Anomaly'
    NEEDS_REVIEW = 'NEEDS_REVIEW', 'Needs Review'
    ANALYSIS_FAILED = 'ANALYSIS_FAILED', 'Analysis Failed'
    NOT_APPLICABLE = 'NOT_APPLICABLE', 'Not Applicable'


class ForensicSeverity(models.TextChoices):
    INFO = 'INFO', 'Info'
    LOW = 'LOW', 'Low'
    MEDIUM = 'MEDIUM', 'Medium'
    HIGH = 'HIGH', 'High'


class ForensicAnalysis(models.Model):
    """Versioned forensic tampering analysis run for a private uploaded document."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        'documents.Document',
        on_delete=models.CASCADE,
        related_name='forensic_analyses',
    )
    screening = models.ForeignKey(
        'screenings.Screening',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='forensic_analyses',
    )
    ocr_result = models.ForeignKey(
        'ocr.OCRResult',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='forensic_analyses',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='forensic_analyses',
    )
    version = models.PositiveIntegerField(default=1)
    status = models.CharField(
        max_length=32,
        choices=ForensicAnalysisStatus.choices,
        default=ForensicAnalysisStatus.PENDING,
        db_index=True,
    )
    engine_version = models.CharField(max_length=64, default='verishield-forensics-1.0')
    summary = models.JSONField(default=dict, blank=True)
    evidence_paths = models.JSONField(default=dict, blank=True)
    duration_ms = models.PositiveIntegerField(null=True, blank=True)
    error_message = models.TextField(blank=True, default='')
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'forensic_analyses'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['document', 'version']),
            models.Index(fields=['user', 'status']),
            models.Index(fields=['screening', 'status']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['document', 'version'],
                name='unique_forensic_analysis_version_per_doc',
            ),
        ]

    def __str__(self):
        return f'ForensicAnalysis v{self.version} ({self.status}) for {self.document_id}'


class ForensicFinding(models.Model):
    """Individual evidence-backed forensic finding tied to an analysis run."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    analysis = models.ForeignKey(
        ForensicAnalysis,
        on_delete=models.CASCADE,
        related_name='findings',
    )
    detection_type = models.CharField(
        max_length=32,
        choices=ForensicDetectionType.choices,
        db_index=True,
    )
    status = models.CharField(
        max_length=32,
        choices=ForensicFindingStatus.choices,
        default=ForensicFindingStatus.NEEDS_REVIEW,
        db_index=True,
    )
    severity = models.CharField(
        max_length=16,
        choices=ForensicSeverity.choices,
        default=ForensicSeverity.INFO,
    )
    title = models.CharField(max_length=160)
    confidence = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    description = models.TextField()
    algorithm_output = models.JSONField(default=dict, blank=True)
    evidence_reference = models.CharField(max_length=255, blank=True, default='')
    bounding_box = models.JSONField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'forensic_findings'
        ordering = ['detection_type', 'created_at']
        indexes = [
            models.Index(fields=['analysis', 'detection_type']),
            models.Index(fields=['analysis', 'status']),
        ]

    def __str__(self):
        return f'{self.detection_type}: {self.status} ({self.severity})'


class AIForensicStatus(models.TextChoices):
    COMPLETED = 'COMPLETED', 'Completed'
    MODEL_UNAVAILABLE = 'MODEL_UNAVAILABLE', 'Model Unavailable'
    UNSUPPORTED_FORMAT = 'UNSUPPORTED_FORMAT', 'Unsupported Format'
    ANALYSIS_FAILED = 'ANALYSIS_FAILED', 'Analysis Failed'


class AIForensicAssessment(models.TextChoices):
    POTENTIAL_ANOMALY = 'POTENTIAL_ANOMALY', 'Potential Manipulation Detected'
    NO_ANOMALY_DETECTED = 'NO_ANOMALY_DETECTED', 'No Anomaly Detected'
    NEEDS_REVIEW = 'NEEDS_REVIEW', 'Needs Review'
    UNAVAILABLE = 'UNAVAILABLE', 'Unavailable'
    FAILED = 'FAILED', 'Failed'


class AIForensicAnalysis(models.Model):
    """Independent deep-learning forensic inference record persisted separately from traditional modules."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        'documents.Document',
        on_delete=models.CASCADE,
        related_name='ai_forensic_analyses',
    )
    screening = models.ForeignKey(
        'screenings.Screening',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='ai_forensic_analyses',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='ai_forensic_analyses',
    )
    version = models.PositiveIntegerField(default=1)
    page_num = models.PositiveIntegerField(default=1)
    input_source_type = models.CharField(max_length=32, default='original_image')
    model_name = models.CharField(max_length=64, db_index=True)
    model_version = models.CharField(max_length=64, blank=True, default='')
    checkpoint_identifier = models.CharField(max_length=160, blank=True, default='')
    device = models.CharField(max_length=32, default='cpu')
    status = models.CharField(
        max_length=32,
        choices=AIForensicStatus.choices,
        default=AIForensicStatus.COMPLETED,
        db_index=True,
    )
    assessment = models.CharField(
        max_length=32,
        choices=AIForensicAssessment.choices,
        default=AIForensicAssessment.NEEDS_REVIEW,
    )
    manipulation_score = models.DecimalField(max_digits=6, decimal_places=5, null=True, blank=True)
    inference_time_ms = models.PositiveIntegerField(null=True, blank=True)
    regions = models.JSONField(default=list, blank=True)
    localization_artifact_path = models.CharField(max_length=255, blank=True, default='')
    reliability_artifact_path = models.CharField(max_length=255, blank=True, default='')
    raw_metadata = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'ai_forensic_analyses'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['document', 'page_num', 'model_name', 'version']),
            models.Index(fields=['user', 'status']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['document', 'page_num', 'model_name', 'version'],
                name='unique_ai_forensic_version_per_doc_page_model',
            ),
        ]

    def __str__(self):
        return f'AIForensicAnalysis({self.model_name} v{self.version} p{self.page_num}: {self.status})'
