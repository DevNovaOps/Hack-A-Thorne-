"""Course catalog and course-skill mapping models."""

from django.db import models

from apps.skills.models import ProficiencyLevel, SkillImportance


class CourseLevel(models.TextChoices):
    """Standardized training qualification and NSQF difficulty levels."""

    FOUNDATION = "FOUNDATION", "Foundation (NSQF 1-3)"
    INTERMEDIATE = "INTERMEDIATE", "Intermediate (NSQF 4-5)"
    ADVANCED = "ADVANCED", "Advanced (NSQF 6+)"
    DIPLOMA = "DIPLOMA", "Diploma"
    CERTIFICATION = "CERTIFICATION", "Short-Term Certification"


class CourseStatus(models.TextChoices):
    """Lifecycle status supporting curriculum alignment and obsolescence tracking."""

    DRAFT = "DRAFT", "Draft"
    ACTIVE = "ACTIVE", "Active"
    NEEDS_REVISION = "NEEDS_REVISION", "Needs Revision"
    OBSOLETE = "OBSOLETE", "Obsolete / Deprecated"
    ARCHIVED = "ARCHIVED", "Archived"


class Course(models.Model):
    """Training course offered by an institution and mapped to an industry and skills."""

    title = models.CharField(max_length=190, db_index=True)
    description = models.TextField(blank=True, default="")
    course_code = models.CharField(max_length=50, unique=True)
    industry = models.ForeignKey(
        "industries.Industry",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="courses",
    )
    institution = models.ForeignKey(
        "institutions.Institution",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="courses",
    )
    duration = models.PositiveIntegerField(
        help_text="Course duration in hours.",
    )
    qualification_required = models.CharField(max_length=150, blank=True, default="")
    course_level = models.CharField(
        max_length=20,
        choices=CourseLevel.choices,
        default=CourseLevel.FOUNDATION,
        db_index=True,
    )
    status = models.CharField(
        max_length=20,
        choices=CourseStatus.choices,
        default=CourseStatus.ACTIVE,
        db_index=True,
    )
    skills = models.ManyToManyField(
        "skills.Skill",
        through="CourseSkill",
        related_name="courses",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "courses_courses"
        ordering = ["title"]
        verbose_name = "Course"
        verbose_name_plural = "Courses"
        constraints = [
            models.CheckConstraint(
                check=models.Q(duration__gt=0),
                name="chk_course_duration_gt_zero",
            ),
        ]
        indexes = [
            models.Index(fields=["industry", "status"], name="idx_course_ind_status"),
            models.Index(fields=["institution", "status"], name="idx_course_inst_status"),
            models.Index(fields=["course_level"], name="idx_course_level"),
        ]

    def __str__(self) -> str:
        return f"{self.course_code} – {self.title}"


class CourseSkill(models.Model):
    """Skill taught or targeted by a course with target proficiency and importance."""

    course = models.ForeignKey(
        Course,
        on_delete=models.CASCADE,
        related_name="course_skills",
    )
    skill = models.ForeignKey(
        "skills.Skill",
        on_delete=models.PROTECT,
        related_name="course_skills",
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
        db_table = "courses_skills"
        ordering = ["course", "skill__name"]
        verbose_name = "Course Skill"
        verbose_name_plural = "Course Skills"
        constraints = [
            models.UniqueConstraint(
                fields=["course", "skill"],
                name="uq_course_skill",
            ),
        ]
        indexes = [
            models.Index(
                fields=["skill", "required_proficiency"],
                name="idx_crs_skill_prof",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.course.course_code} – {self.skill.name} ({self.required_proficiency})"
