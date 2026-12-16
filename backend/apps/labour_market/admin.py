"""Admin configuration for labour-market job postings and skill requirements."""

from django.contrib import admin

from apps.labour_market.models import JobPosting, JobRequiredSkill


class JobRequiredSkillInline(admin.TabularInline):
    model = JobRequiredSkill
    extra = 1
    autocomplete_fields = ("skill",)


@admin.register(JobPosting)
class JobPostingAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "employer",
        "job_role",
        "district",
        "employment_type",
        "source_type",
        "posted_date",
        "is_active",
    )
    list_filter = (
        "is_active",
        "employment_type",
        "source_type",
        "job_role__industry",
        "district__state",
    )
    search_fields = (
        "title",
        "employer__company_name",
        "job_role__title",
        "district__name",
        "source_name",
    )
    list_select_related = ("employer", "job_role", "job_role__industry", "district")
    inlines = (JobRequiredSkillInline,)
    ordering = ("-posted_date", "-created_at")


@admin.register(JobRequiredSkill)
class JobRequiredSkillAdmin(admin.ModelAdmin):
    list_display = ("job_posting", "skill", "required_proficiency", "importance")
    list_filter = ("required_proficiency", "importance", "skill__skill_type")
    search_fields = ("job_posting__title", "skill__name")
    list_select_related = ("job_posting", "skill")
