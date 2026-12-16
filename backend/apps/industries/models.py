"""Industry and occupational job role models."""

from django.db import models


class ExperienceLevel(models.TextChoices):
    """Standardized occupational experience tiers."""

    ENTRY = "ENTRY", "Entry Level"
    MID = "MID", "Mid Level"
    SENIOR = "SENIOR", "Senior Level"
    LEAD = "LEAD", "Lead / Principal"


class Industry(models.Model):
    """Economic industry and sector classification."""

    name = models.CharField(max_length=150, unique=True)
    description = models.TextField(blank=True, default="")
    sector_classification = models.CharField(max_length=100, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "industries_industries"
        ordering = ["name"]
        verbose_name = "Industry"
        verbose_name_plural = "Industries"
        indexes = [
            models.Index(
                fields=["sector_classification", "is_active"],
                name="idx_industry_sector_active",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class JobRole(models.Model):
    """Canonical occupational job role within an industry."""

    title = models.CharField(max_length=150)
    industry = models.ForeignKey(
        Industry,
        on_delete=models.PROTECT,
        related_name="job_roles",
    )
    description = models.TextField(blank=True, default="")
    experience_level = models.CharField(
        max_length=20,
        choices=ExperienceLevel.choices,
        default=ExperienceLevel.ENTRY,
        db_index=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "industries_job_roles"
        ordering = ["industry__name", "title"]
        verbose_name = "Job Role"
        verbose_name_plural = "Job Roles"
        constraints = [
            models.UniqueConstraint(
                fields=["industry", "title"],
                name="uq_job_role_industry_title",
            ),
        ]
        indexes = [
            models.Index(
                fields=["industry", "is_active"],
                name="idx_job_role_ind_active",
            ),
            models.Index(fields=["title"], name="idx_job_role_title"),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.industry.name})"
