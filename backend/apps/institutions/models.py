"""Training and educational institution models."""

from django.conf import settings
from django.db import models

from apps.accounts.constants import VerificationStatus


class InstitutionType(models.TextChoices):
    """Categories of training providers and academic institutions."""

    ITI = "ITI", "Industrial Training Institute (ITI)"
    POLYTECHNIC = "POLYTECHNIC", "Polytechnic"
    UNIVERSITY = "UNIVERSITY", "University / College"
    SKILL_CENTER = "SKILL_CENTER", "Skill Development Center"
    CORPORATE_ACADEMY = "CORPORATE_ACADEMY", "Corporate Training Academy"
    OTHER = "OTHER", "Other"


class Institution(models.Model):
    """Skill-development or academic institution optionally linked to an INSTITUTE User."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="institution_profile",
        null=True,
        blank=True,
    )
    name = models.CharField(max_length=190, db_index=True)
    institution_type = models.CharField(
        max_length=30,
        choices=InstitutionType.choices,
        default=InstitutionType.SKILL_CENTER,
        db_index=True,
    )
    district = models.ForeignKey(
        "locations.District",
        on_delete=models.PROTECT,
        related_name="institutions",
    )
    address = models.TextField(blank=True, default="")
    affiliation = models.CharField(max_length=190, blank=True, default="")
    verification_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "institutions_institutions"
        ordering = ["name"]
        verbose_name = "Institution"
        verbose_name_plural = "Institutions"
        constraints = [
            models.UniqueConstraint(
                fields=["name", "district"],
                name="uq_institution_name_district",
            ),
        ]
        indexes = [
            models.Index(
                fields=["district", "institution_type"],
                name="idx_inst_dist_type",
            ),
            models.Index(fields=["verification_status"], name="idx_inst_verif"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.district.name})"
