"""Database models for Phase 5 biometric 1:1 face verification (no raw embeddings persisted)."""

import uuid

from django.conf import settings
from django.db import models


class FaceVerificationStatus(models.TextChoices):
    MATCH = 'MATCH', 'Match'
    NO_MATCH = 'NO_MATCH', 'No Match'
    INCONCLUSIVE = 'INCONCLUSIVE', 'Inconclusive'
    LIVENESS_REVIEW = 'LIVENESS_REVIEW', 'Liveness Review Required'
    LIVENESS_NOT_VERIFIED = 'LIVENESS_NOT_VERIFIED', 'Liveness Not Verified'
    PROCESSING_FAILED = 'PROCESSING_FAILED', 'Processing Failed'


class LivenessStatus(models.TextChoices):
    LIVE_EVIDENCE = 'LIVE_EVIDENCE', 'Live Capture Evidence'
    PRINT_ATTACK_SUSPECTED = 'PRINT_ATTACK_SUSPECTED', 'Print Attack Suspected'
    SCREEN_REPLAY_SUSPECTED = 'SCREEN_REPLAY_SUSPECTED', 'Screen Replay Suspected'
    LIVENESS_REVIEW = 'LIVENESS_REVIEW', 'Liveness Review'
    LIVENESS_NOT_VERIFIED = 'LIVENESS_NOT_VERIFIED', 'Liveness Not Verified'
    LIVENESS_UNAVAILABLE = 'LIVENESS_UNAVAILABLE', 'Liveness Unavailable'
    INSUFFICIENT_EVIDENCE = 'INSUFFICIENT_EVIDENCE', 'Insufficient Evidence'


class OfficerReviewDecision(models.TextChoices):
    PENDING = 'PENDING', 'Pending'
    APPROVED = 'APPROVED', 'Approved'
    REJECTED = 'REJECTED', 'Rejected'
    ESCALATED = 'ESCALATED', 'Escalated for Secondary Inspection'


class FaceVerification(models.Model):
    """Privacy-preserving 1:1 face verification record (raw embeddings stay strictly in memory)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    screening = models.ForeignKey(
        'screenings.Screening',
        on_delete=models.CASCADE,
        related_name='face_verifications',
    )
    document = models.ForeignKey(
        'documents.Document',
        on_delete=models.CASCADE,
        related_name='face_verifications',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='face_verifications',
    )
    version = models.PositiveIntegerField(default=1)
    source_page = models.PositiveIntegerField(default=1)
    capture_source = models.CharField(max_length=20, default='upload')
    consent_given = models.BooleanField(default=False)
    consent_timestamp = models.DateTimeField(null=True, blank=True)
    # Short-lived private selfie path under PRIVATE_MEDIA_ROOT (never public, subject to retention deletion)
    selfie_storage_path = models.CharField(max_length=255, blank=True, default='')

    verification_status = models.CharField(
        max_length=32,
        choices=FaceVerificationStatus.choices,
        default=FaceVerificationStatus.INCONCLUSIVE,
        db_index=True,
    )
    model_name = models.CharField(max_length=80, blank=True, default='')
    model_version = models.CharField(max_length=40, blank=True, default='')
    detector_model = models.CharField(max_length=80, blank=True, default='')
    similarity_metric = models.CharField(max_length=24, default='cosine')
    similarity_score = models.DecimalField(max_digits=6, decimal_places=5, null=True, blank=True)
    threshold_version = models.CharField(max_length=80, blank=True, default='')
    threshold_calibrated = models.BooleanField(default=False)

    document_face = models.JSONField(default=dict, blank=True)
    selfie_face = models.JSONField(default=dict, blank=True)
    document_quality = models.JSONField(default=dict, blank=True)
    selfie_quality = models.JSONField(default=dict, blank=True)
    liveness_status = models.CharField(
        max_length=32,
        choices=LivenessStatus.choices,
        default=LivenessStatus.LIVENESS_NOT_VERIFIED,
        db_index=True,
    )
    liveness_details = models.JSONField(default=dict, blank=True)
    stages = models.JSONField(default=list, blank=True)
    explanation = models.TextField(blank=True, default='')
    probability_disclaimer = models.TextField(blank=True, default='')
    error_message = models.TextField(blank=True, default='')
    processing_time_ms = models.PositiveIntegerField(null=True, blank=True)

    manual_review_required = models.BooleanField(default=True)
    officer_review_decision = models.CharField(
        max_length=24,
        choices=OfficerReviewDecision.choices,
        default=OfficerReviewDecision.PENDING,
        db_index=True,
    )
    officer_review_notes = models.TextField(blank=True, default='')
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_face_verifications',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'face_verifications'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['screening', 'created_at']),
            models.Index(fields=['document', 'verification_status']),
            models.Index(fields=['user', 'created_at']),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=['screening', 'version'],
                name='unique_face_verification_version_per_screening',
            ),
        ]

    def __str__(self):
        return f'FaceVerification v{self.version} ({self.verification_status}) for {self.screening_id}'
