"""Shared domain constants and choice enums for accounts and profiles."""

from django.db import models


class VerificationStatus(models.TextChoices):
    """Verification lifecycle status for profiles and credentials."""

    PENDING = "PENDING", "Pending"
    VERIFIED = "VERIFIED", "Verified"
    REJECTED = "REJECTED", "Rejected"
