"""Admin configuration for student profiles and student skills."""

from django.contrib import admin

from apps.students.models import StudentProfile, StudentSkill


class StudentSkillInline(admin.TabularInline):
    model = StudentSkill
    extra = 1
    autocomplete_fields = ("skill",)


@admin.register(StudentProfile)
class StudentProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "qualification",
        "specialization",
        "district",
        "graduation_year",
        "created_at",
    )
    list_filter = ("graduation_year", "district__state", "district")
    search_fields = (
        "user__email",
        "user__full_name",
        "qualification",
        "specialization",
        "district__name",
    )
    list_select_related = ("user", "district", "district__state")
    inlines = (StudentSkillInline,)
    ordering = ("-created_at",)


@admin.register(StudentSkill)
class StudentSkillAdmin(admin.ModelAdmin):
    list_display = (
        "student",
        "skill",
        "proficiency_level",
        "years_of_experience",
        "verified_status",
    )
    list_filter = ("proficiency_level", "verified_status", "skill__skill_type")
    search_fields = ("student__user__email", "student__user__full_name", "skill__name")
    list_select_related = ("student", "student__user", "skill")
