"""Extensible audit logging models for authentication and future screening events."""

import uuid

from django.conf import settings
from django.db import models


class AuditEventType(models.TextChoices):
    """Standardized audit event types."""

    USER_REGISTERED = 'USER_REGISTERED', 'User Registered'
    LOGIN_SUCCESS = 'LOGIN_SUCCESS', 'Login Success'
    LOGIN_FAILED = 'LOGIN_FAILED', 'Login Failed'
    LOGOUT = 'LOGOUT', 'Logout'
    TOKEN_REFRESHED = 'TOKEN_REFRESHED', 'Token Refreshed'
    PROFILE_UPDATED = 'PROFILE_UPDATED', 'Profile Updated'
    PASSWORD_CHANGED = 'PASSWORD_CHANGED', 'Password Changed'
    PASSWORD_RESET_REQUESTED = 'PASSWORD_RESET_REQUESTED', 'Password Reset Requested'
    PASSWORD_RESET_COMPLETED = 'PASSWORD_RESET_COMPLETED', 'Password Reset Completed'
    DOCUMENT_UPLOADED = 'DOCUMENT_UPLOADED', 'Document Uploaded'
    DOCUMENT_DELETED = 'DOCUMENT_DELETED', 'Document Deleted'
    SCREENING_CREATED = 'SCREENING_CREATED', 'Screening Created'
    SCREENING_STATUS_UPDATED = 'SCREENING_STATUS_UPDATED', 'Screening Status Updated'
    OCR_STARTED = 'OCR_STARTED', 'OCR Started'
    OCR_COMPLETED = 'OCR_COMPLETED', 'OCR Completed'
    OCR_FAILED = 'OCR_FAILED', 'OCR Failed'
    DOCUMENT_VALIDATED = 'DOCUMENT_VALIDATED', 'Document Validated'
    FORENSIC_ANALYSIS_STARTED = 'FORENSIC_ANALYSIS_STARTED', 'Forensic Analysis Started'
    FORENSIC_ANALYSIS_COMPLETED = 'FORENSIC_ANALYSIS_COMPLETED', 'Forensic Analysis Completed'
    FORENSIC_ANALYSIS_FAILED = 'FORENSIC_ANALYSIS_FAILED', 'Forensic Analysis Failed'
    AI_FORENSIC_STARTED = 'AI_FORENSIC_STARTED', 'AI Forensic Analysis Started'
    AI_FORENSIC_COMPLETED = 'AI_FORENSIC_COMPLETED', 'AI Forensic Analysis Completed'
    AI_FORENSIC_FAILED = 'AI_FORENSIC_FAILED', 'AI Forensic Analysis Failed'
    FACE_VERIFICATION_STARTED = 'FACE_VERIFICATION_STARTED', 'Face Verification Started'
    FACE_VERIFICATION_COMPLETED = 'FACE_VERIFICATION_COMPLETED', 'Face Verification Completed'
    FACE_VERIFICATION_FAILED = 'FACE_VERIFICATION_FAILED', 'Face Verification Failed'
    FACE_VERIFICATION_REVIEWED = 'FACE_VERIFICATION_REVIEWED', 'Face Verification Reviewed'
    RISK_ASSESSMENT_CALCULATED = 'RISK_ASSESSMENT_CALCULATED', 'Risk Assessment Calculated'
    RISK_ASSESSMENT_REVIEWED = 'RISK_ASSESSMENT_REVIEWED', 'Risk Assessment Reviewed'
    REPORT_GENERATED = 'REPORT_GENERATED', 'Screening Report Generated'
    REPORT_PDF_DOWNLOADED = 'REPORT_PDF_DOWNLOADED', 'Screening Report PDF Downloaded'
    REPORT_JSON_EXPORTED = 'REPORT_JSON_EXPORTED', 'Screening Report JSON Exported'
    WATCHLIST_ENTRY_CREATED = 'WATCHLIST_ENTRY_CREATED', 'Watchlist Entry Created'
    WATCHLIST_ENTRY_UPDATED = 'WATCHLIST_ENTRY_UPDATED', 'Watchlist Entry Updated'
    WATCHLIST_ENTRY_STATUS_CHANGED = 'WATCHLIST_ENTRY_STATUS_CHANGED', 'Watchlist Entry Status Changed'
    WATCHLIST_CHECK_RUN = 'WATCHLIST_CHECK_RUN', 'Watchlist Screening Check Run'
    WATCHLIST_MATCH_REVIEWED = 'WATCHLIST_MATCH_REVIEWED', 'Watchlist Match Reviewed'


class AuditLog(models.Model):
    """Immutable audit record for security and screening compliance events."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_logs',
    )
    event_type = models.CharField(max_length=64, db_index=True)
    entity_type = models.CharField(max_length=64, default='auth', db_index=True)
    entity_id = models.CharField(max_length=64, blank=True, default='')
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True, default='')
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = 'audit_logs'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['event_type', 'created_at']),
            models.Index(fields=['entity_type', 'entity_id']),
        ]

    def __str__(self):
        actor = self.user.email if self.user else 'anonymous'
        return f'{self.event_type} ({actor}) @ {self.created_at.isoformat()}'
