"""Admin configuration for skill taxonomy models."""

from django.contrib import admin

from apps.skills.models import Skill, SkillCategory


@admin.register(SkillCategory)
class SkillCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "created_at")
    search_fields = ("name", "description")
    ordering = ("name",)


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "skill_type", "is_active", "created_at")
    list_filter = ("category", "skill_type", "is_active")
    search_fields = ("name", "description", "category__name")
    list_select_related = ("category",)
    ordering = ("name",)
