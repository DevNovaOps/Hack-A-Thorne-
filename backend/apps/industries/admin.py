"""Admin configuration for industry and job role models."""

from django.contrib import admin

from apps.industries.models import Industry, JobRole


@admin.register(Industry)
class IndustryAdmin(admin.ModelAdmin):
    list_display = ("name", "sector_classification", "is_active", "created_at")
    list_filter = ("is_active", "sector_classification")
    search_fields = ("name", "sector_classification", "description")
    ordering = ("name",)


@admin.register(JobRole)
class JobRoleAdmin(admin.ModelAdmin):
    list_display = ("title", "industry", "experience_level", "is_active", "created_at")
    list_filter = ("industry", "experience_level", "is_active")
    search_fields = ("title", "industry__name", "description")
    list_select_related = ("industry",)
    ordering = ("industry__name", "title")
