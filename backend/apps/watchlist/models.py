"""Database models for security watchlist alerts and explainable screening cross-check matches."""

import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


def generate_watchlist_id() -> str:
    stamp = timezone.now().strftime('%Y%m%d')
    suffix = uuid.uuid4().hex[:6].upper()
    return f'WL-{stamp}-{suffix}'


class WatchlistSeverity(models.TextChoices):
    CRITICAL = 'CRITICAL', 'Critical'
    HIGH = 'HIGH', 'High'
    MEDIUM = 'MEDIUM', 'Medium'
    LOW = 'LOW', 'Low'


class WatchlistStatus(models.TextChoices):
    ACTIVE = 'ACTIVE', 'Active'
    INACTIVE = 'INACTIVE', 'Inactive'
    ARCHIVED = 'ARCHIVED', 'Archived'


class WatchlistMatchType(models.TextChoices):
    EXACT_IDENTIFIER_MATCH = 'EXACT_IDENTIFIER_MATCH', 'Exact Identifier Match'
    APPROXIMATE_NAME_MATCH = 'APPROXIMATE_NAME_MATCH', 'Approximate Name Match'


class WatchlistMatchReviewStatus(models.TextChoices):
    PENDING_REVIEW = 'PENDING_REVIEW', 'Pending Officer Review'
    CONFIRMED = 'CONFIRMED', 'Confirmed by Officer'
    DISMISSED = 'DISMISSED', 'Dismissed as False Positive'


class WatchlistEntry(models.Model):
    """Persistent security watchlist alert storing masked identifiers and salted SHA-256 lookup hash."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    watchlist_id = models.CharField(max_length=40, unique=True, default=generate_watchlist_id, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='watchlist_entries',
    )
    subject_name = models.CharField(max_length=200, db_index=True)
    normalized_name = models.CharField(max_length=200, db_index=True, blank=True, default='')
    document_type = models.CharField(max_length=32, blank=True, default='PASSPORT')
    # Never persist raw plaintext identifiers unnecessarily — store masked display value + SHA-256 lookup hash
    document_number_masked = models.CharField(max_length=40, blank=True, default='')
    document_number_hash = models.CharField(max_length=64, blank=True, default='', db_index=True)
    reason = models.TextField()
    severity = models.CharField(
        max_length=16,
        choices=WatchlistSeverity.choices,
        default=WatchlistSeverity.HIGH,
        db_index=True,
    )
    status = models.CharField(
        max_length=16,
        choices=WatchlistStatus.choices,
        default=WatchlistStatus.ACTIVE,
        db_index=True,
    )
    supporting_reference = models.CharField(max_length=255, blank=True, default='')
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_watchlist_entries',
    )
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_watchlist_entries',
    )
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'watchlist_entries'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['user', 'status', 'severity']),
            models.Index(fields=['user', 'document_number_hash']),
        ]

    def __str__(self):
        return f'{self.watchlist_id} — {self.subject_name} ({self.severity}/{self.status})'


class WatchlistMatch(models.Model):
    """Explainable cross-check match between a screening case and an active WatchlistEntry.

    Never constitutes an automatic adverse decision; officer review is mandatory.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    screening = models.ForeignKey(
        'screenings.Screening',
        on_delete=models.CASCADE,
        related_name='watchlist_matches',
    )
    watchlist_entry = models.ForeignKey(
        WatchlistEntry,
        on_delete=models.CASCADE,
        related_name='screening_matches',
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='watchlist_matches',
    )
    match_type = models.CharField(max_length=32, choices=WatchlistMatchType.choices, db_index=True)
    matched_field = models.CharField(max_length=64, default='document_number')
    similarity_score = models.DecimalField(max_digits=5, decimal_places=4, default=1.0)
    explanation = models.TextField()
    review_status = models.CharField(
        max_length=24,
        choices=WatchlistMatchReviewStatus.choices,
        default=WatchlistMatchReviewStatus.PENDING_REVIEW,
        db_index=True,
    )
    review_notes = models.TextField(blank=True, default='')
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='reviewed_watchlist_matches',
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'watchlist_matches'
        ordering = ['-similarity_score', '-created_at']
        constraints = [
            models.UniqueConstraint(
                fields=['screening', 'watchlist_entry', 'match_type'],
                name='unique_watchlist_match_per_screening_entry_type',
            ),
        ]

    def __str__(self):
        return f'{self.screening_id} ↔ {self.watchlist_entry.watchlist_id} ({self.match_type})'
