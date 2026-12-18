"""Document models for VeriShield AI secure document management."""

import uuid

from django.conf import settings
from django.db import models


class DocumentType(models.TextChoices):
    """Supported identity and travel document categories."""

    PASSPORT = 'PASSPORT', 'Passport'
    VISA = 'VISA', 'Visa'
    NATIONAL_ID = 'NATIONAL_ID', 'National Identity Card'
    AADHAAR = 'AADHAAR', 'Aadhaar Card'
    DRIVING_LICENSE = 'DRIVING_LICENSE', 'Driving Licence'
    PERMIT = 'PERMIT', 'Permit'
    TRAVEL_AUTHORIZATION = 'TRAVEL_AUTHORIZATION', 'Travel Authorization'
    OTHER = 'OTHER', 'Other'


class DocumentUploadStatus(models.TextChoices):
    """Lifecycle status of an uploaded document."""

    UPLOADED = 'UPLOADED', 'Uploaded'
    VALIDATED = 'VALIDATED', 'Validated'
    FAILED = 'FAILED', 'Failed'
    ARCHIVED = 'ARCHIVED', 'Archived'


class Document(models.Model):
    """Private identity document metadata owned by a single VeriShield AI user."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='documents',
    )
    document_type = models.CharField(
        max_length=32,
        choices=DocumentType.choices,
        default=DocumentType.PASSPORT,
        db_index=True,
    )
    original_filename = models.CharField(max_length=255)
    stored_filename = models.CharField(max_length=255, unique=True)
    file_path = models.CharField(max_length=255, unique=True)
    file_size = models.BigIntegerField()
    mime_type = models.CharField(max_length=100)
    document_number = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    upload_status = models.CharField(
        max_length=24,
        choices=DocumentUploadStatus.choices,
        default=DocumentUploadStatus.UPLOADED,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'documents'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'created_at']),
            models.Index(fields=['user', 'document_type']),
            models.Index(fields=['upload_status']),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(file_size__gt=0),
                name='documents_file_size_positive',
            ),
        ]

    def __str__(self):
        return f'{self.document_type} ({self.original_filename})'
