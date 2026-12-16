"""Skill taxonomy models reusable across students, courses, and job postings."""

from django.db import models


class SkillType(models.TextChoices):
    """Classification of skill nature."""

    TECHNICAL = "TECHNICAL", "Technical"
    SOFT = "SOFT", "Soft"
    DOMAIN = "DOMAIN", "Domain / Occupational"
    DIGITAL = "DIGITAL", "Digital"


class ProficiencyLevel(models.TextChoices):
    """Standardized skill proficiency scale across learners, courses, and jobs."""

    BEGINNER = "BEGINNER", "Beginner"
    INTERMEDIATE = "INTERMEDIATE", "Intermediate"
    ADVANCED = "ADVANCED", "Advanced"
    EXPERT = "EXPERT", "Expert"


class SkillImportance(models.TextChoices):
    """Priority level of a skill within a course or job posting."""

    CORE = "CORE", "Core / Mandatory"
    PREFERRED = "PREFERRED", "Preferred"
    OPTIONAL = "OPTIONAL", "Optional"


class SkillCategory(models.Model):
    """Grouping category for organizing platform skills."""

    name = models.CharField(max_length=120, unique=True)
    description = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "skills_categories"
        ordering = ["name"]
        verbose_name = "Skill Category"
        verbose_name_plural = "Skill Categories"

    def __str__(self) -> str:
        return self.name


class Skill(models.Model):
    """Canonical skill definition shared across courses, students, and job demand."""

    name = models.CharField(max_length=150, unique=True)
    category = models.ForeignKey(
        SkillCategory,
        on_delete=models.PROTECT,
        related_name="skills",
    )
    description = models.TextField(blank=True, default="")
    skill_type = models.CharField(
        max_length=20,
        choices=SkillType.choices,
        default=SkillType.TECHNICAL,
        db_index=True,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "skills_skills"
        ordering = ["name"]
        verbose_name = "Skill"
        verbose_name_plural = "Skills"
        indexes = [
            models.Index(fields=["category", "skill_type"], name="idx_skill_cat_type"),
            models.Index(fields=["is_active", "skill_type"], name="idx_skill_active_type"),
        ]

    def __str__(self) -> str:
        return f"{self.name} [{self.skill_type}]"
