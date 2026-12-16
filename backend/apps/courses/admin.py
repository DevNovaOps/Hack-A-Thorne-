"""Admin configuration for courses and course skill mappings."""

from django.contrib import admin

from apps.courses.models import Course, CourseSkill


class CourseSkillInline(admin.TabularInline):
    model = CourseSkill
    extra = 1
    autocomplete_fields = ("skill",)


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = (
        "course_code",
        "title",
        "industry",
        "institution",
        "course_level",
        "duration",
        "status",
    )
    list_filter = ("status", "course_level", "industry", "institution")
    search_fields = ("course_code", "title", "description", "institution__name")
    list_select_related = ("industry", "institution")
    inlines = (CourseSkillInline,)
    ordering = ("title",)


@admin.register(CourseSkill)
class CourseSkillAdmin(admin.ModelAdmin):
    list_display = ("course", "skill", "required_proficiency", "importance")
    list_filter = ("required_proficiency", "importance", "skill__skill_type")
    search_fields = ("course__course_code", "course__title", "skill__name")
    list_select_related = ("course", "skill")
