"""Labour-market job demand and skill signal models."""

from django.db import models

from apps.skills.models import ProficiencyLevel, SkillImportance


class EmploymentType(models.TextChoices):
    """Employment engagement types tracked in job demand signals."""

    FULL_TIME = "FULL_TIME", "Full-Time"
    PART_TIME = "PART_TIME", "Part-Time"
    CONTRACT = "CONTRACT", "Contract"
    APPRENTICESHIP = "APPRENTICESHIP", "Apprenticeship"
    INTERNSHIP = "INTERNSHIP", "Internship"


class SourceType(models.TextChoices):
    """Provenance category for labour-market demand signals."""

    EMPLOYER_DIRECT = "EMPLOYER_DIRECT", "Employer Direct"
    JOB_PORTAL = "JOB_PORTAL", "Job Portal"
    GOVERNMENT_PORTAL = "GOVERNMENT_PORTAL", "Government Portal"
    EMPLOYER_SURVEY = "EMPLOYER_SURVEY", "Employer Survey"
    INDUSTRY_CONSULTATION = "INDUSTRY_CONSULTATION", "Industry Consultation"
    OTHER = "OTHER", "Other"


class JobPosting(models.Model):
    """Job demand record with employer, role, district, and source provenance."""

    employer = models.ForeignKey(
        "employers.EmployerProfile",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="job_postings",
    )
    job_role = models.ForeignKey(
        "industries.JobRole",
        on_delete=models.PROTECT,
        related_name="job_postings",
    )
    district = models.ForeignKey(
        "locations.District",
        on_delete=models.PROTECT,
        related_name="job_postings",
    )
    title = models.CharField(max_length=190, db_index=True)
    description = models.TextField()
    employment_type = models.CharField(
        max_length=20,
        choices=EmploymentType.choices,
        default=EmploymentType.FULL_TIME,
        db_index=True,
    )
    experience_required = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        default=0,
        help_text="Minimum years of experience required.",
    )
    salary_min = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    salary_max = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    posted_date = models.DateField(db_index=True)
    closing_date = models.DateField(null=True, blank=True)
    source_type = models.CharField(
        max_length=30,
        choices=SourceType.choices,
        default=SourceType.EMPLOYER_DIRECT,
        db_index=True,
    )
    source_name = models.CharField(max_length=150, blank=True, default="")
    source_url = models.URLField(max_length=500, blank=True, default="")
    collected_at = models.DateTimeField(auto_now_add=True, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    skills = models.ManyToManyField(
        "skills.Skill",
        through="JobRequiredSkill",
        related_name="job_postings",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "labour_market_job_postings"
        ordering = ["-posted_date", "-created_at"]
        verbose_name = "Job Posting"
        verbose_name_plural = "Job Postings"
        constraints = [
            models.CheckConstraint(
                check=models.Q(experience_required__gte=0),
                name="chk_job_exp_nonneg",
            ),
            models.CheckConstraint(
                check=models.Q(salary_min__isnull=True) | models.Q(salary_min__gte=0),
                name="chk_job_sal_min_nonneg",
            ),
            models.CheckConstraint(
                check=models.Q(salary_max__isnull=True) | models.Q(salary_max__gte=0),
                name="chk_job_sal_max_nonneg",
            ),
            models.CheckConstraint(
                check=(
                    models.Q(salary_min__isnull=True)
                    | models.Q(salary_max__isnull=True)
                    | models.Q(salary_max__gte=models.F("salary_min"))
                ),
                name="chk_job_sal_range",
            ),
            models.CheckConstraint(
                check=(
                    models.Q(closing_date__isnull=True)
                    | models.Q(closing_date__gte=models.F("posted_date"))
                ),
                name="chk_job_closing_after_posted",
            ),
        ]
        indexes = [
            models.Index(
                fields=["district", "is_active", "posted_date"],
                name="idx_job_dist_active_date",
            ),
            models.Index(
                fields=["job_role", "district", "is_active"],
                name="idx_job_role_dist_active",
            ),
            models.Index(
                fields=["employer", "is_active"],
                name="idx_job_emp_active",
            ),
            models.Index(
                fields=["source_type", "collected_at"],
                name="idx_job_src_collected",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.district.name})"


class JobRequiredSkill(models.Model):
    """Skill demand requirement associated with a job posting."""

    job_posting = models.ForeignKey(
        JobPosting,
        on_delete=models.CASCADE,
        related_name="required_skills",
    )
    skill = models.ForeignKey(
        "skills.Skill",
        on_delete=models.PROTECT,
        related_name="job_requirements",
    )
    required_proficiency = models.CharField(
        max_length=20,
        choices=ProficiencyLevel.choices,
        default=ProficiencyLevel.INTERMEDIATE,
        db_index=True,
    )
    importance = models.CharField(
        max_length=20,
        choices=SkillImportance.choices,
        default=SkillImportance.CORE,
        db_index=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "labour_market_job_required_skills"
        ordering = ["job_posting", "skill__name"]
        verbose_name = "Job Required Skill"
        verbose_name_plural = "Job Required Skills"
        constraints = [
            models.UniqueConstraint(
                fields=["job_posting", "skill"],
                name="uq_job_posting_skill",
            ),
        ]
        indexes = [
            models.Index(
                fields=["skill", "required_proficiency"],
                name="idx_job_req_skill_prof",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.job_posting.title} – {self.skill.name} ({self.required_proficiency})"
