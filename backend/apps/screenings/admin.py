from django.contrib import admin

from .models import Screening


@admin.register(Screening)
class ScreeningAdmin(admin.ModelAdmin):
    list_display = ('case_number', 'user', 'document', 'screening_status', 'risk_score', 'created_at')
    list_filter = ('screening_status', 'created_at')
    search_fields = ('case_number', 'user__email', 'document__original_filename')
    readonly_fields = ('id', 'case_number', 'created_at', 'updated_at')
