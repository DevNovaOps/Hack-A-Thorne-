"""Employer organization profile models."""

from django.conf import settings
from django.db import models

from apps.accounts.constants import VerificationStatus


class CompanySize(models.TextChoices):
    """Organization headcount tiers."""

    MICRO = "MICRO", "Micro (1-10)"
    SMALL = "SMALL", "Small (11-50)"
    MEDIUM = "MEDIUM", "Medium (51-250)"
    LARGE = "LARGE", "Large (251-1000)"
    ENTERPRISE = "ENTERPRISE", "Enterprise (1000+)"


class EmployerProfile(models.Model):
    """Employer profile linked one-to-one with a platform User account."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="employer_profile",
    )
    company_name = models.CharField(max_length=190, db_index=True)
    industry = models.ForeignKey(
        "industries.Industry",
        on_delete=models.PROTECT,
        related_name="employers",
    )
    district = models.ForeignKey(
        "locations.District",
        on_delete=models.PROTECT,
        related_name="employers",
    )
    company_size = models.CharField(
        max_length=20,
        choices=CompanySize.choices,
        default=CompanySize.SMALL,
        db_index=True,
    )
    website = models.URLField(max_length=255, blank=True, default="")
    description = models.TextField(blank=True, default="")
    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "employers_profiles"
        ordering = ["company_name"]
        verbose_name = "Employer Profile"
        verbose_name_plural = "Employer Profiles"
        indexes = [
            models.Index(fields=["industry", "district"], name="idx_emp_ind_dist"),
            models.Index(fields=["verification_status"], name="idx_emp_verif"),
        ]

    def __str__(self) -> str:
        return f"{self.company_name} ({self.district.name})"
