"""Admin configuration for location models."""

from django.contrib import admin

from apps.locations.models import District, State


@admin.register(State)
class StateAdmin(admin.ModelAdmin):
    list_display = ("name", "code", "created_at")
    search_fields = ("name", "code")
    ordering = ("name",)


@admin.register(District)
class DistrictAdmin(admin.ModelAdmin):
    list_display = ("name", "state", "code", "created_at")
    list_filter = ("state",)
    search_fields = ("name", "code", "state__name")
    list_select_related = ("state",)
    ordering = ("state__name", "name")
