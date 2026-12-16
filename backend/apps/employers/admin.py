"""Admin configuration for employer profiles."""

from django.contrib import admin

from apps.employers.models import EmployerProfile


@admin.register(EmployerProfile)
class EmployerProfileAdmin(admin.ModelAdmin):
    list_display = (
        "company_name",
        "user",
        "industry",
        "district",
        "company_size",
        "verification_status",
        "created_at",
    )
    list_filter = ("verification_status", "company_size", "industry", "district__state")
    search_fields = ("company_name", "user__email", "user__full_name", "district__name")
    list_select_related = ("user", "industry", "district", "district__state")
    ordering = ("company_name",)
