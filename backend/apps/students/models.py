"""Student profile and student skill proficiency models."""

from django.conf import settings
from django.db import models

from apps.accounts.constants import VerificationStatus
from apps.skills.models import ProficiencyLevel


class StudentProfile(models.Model):
    """Learner/candidate profile linked one-to-one with a platform User."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="student_profile",
    )
    qualification = models.CharField(max_length=150)
    specialization = models.CharField(max_length=150, blank=True, default="")
    district = models.ForeignKey(
        "locations.District",
        on_delete=models.PROTECT,
        related_name="students",
    )
    graduation_year = models.PositiveSmallIntegerField(null=True, blank=True)
    career_interest = models.TextField(blank=True, default="")
    skills = models.ManyToManyField(
        "skills.Skill",
        through="StudentSkill",
        related_name="students",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "students_profiles"
        ordering = ["-created_at"]
        verbose_name = "Student Profile"
        verbose_name_plural = "Student Profiles"
        indexes = [
            models.Index(
                fields=["district", "graduation_year"],
                name="idx_stu_dist_grad",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.user.full_name} ({self.qualification})"


class StudentSkill(models.Model):
    """Normalized skill proficiency record for a student."""

    student = models.ForeignKey(
        StudentProfile,
        on_delete=models.CASCADE,
        related_name="student_skills",
    )
    skill = models.ForeignKey(
        "skills.Skill",
        on_delete=models.PROTECT,
        related_name="student_skills",
    )
    proficiency_level = models.CharField(
        max_length=20,
        choices=ProficiencyLevel.choices,
        default=ProficiencyLevel.BEGINNER,
        db_index=True,
    )
    years_of_experience = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        default=0,
    )
    verified_status = models.CharField(
        max_length=20,
        choices=VerificationStatus.choices,
        default=VerificationStatus.PENDING,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "students_skills"
        ordering = ["student", "skill__name"]
        verbose_name = "Student Skill"
        verbose_name_plural = "Student Skills"
        constraints = [
            models.UniqueConstraint(
                fields=["student", "skill"],
                name="uq_student_skill",
            ),
            models.CheckConstraint(
                check=models.Q(years_of_experience__gte=0),
                name="chk_student_skill_exp_nonneg",
            ),
        ]
        indexes = [
            models.Index(
                fields=["skill", "proficiency_level"],
                name="idx_stu_skill_prof",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.student.user.email} – {self.skill.name} ({self.proficiency_level})"
