"""Admin configuration for training institutions."""

from django.contrib import admin

from apps.institutions.models import Institution


@admin.register(Institution)
class InstitutionAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "institution_type",
        "district",
        "affiliation",
        "verification_status",
        "created_at",
    )
    list_filter = ("institution_type", "verification_status", "district__state")
    search_fields = ("name", "affiliation", "district__name", "user__email")
    list_select_related = ("user", "district", "district__state")
    ordering = ("name",)
