from django.contrib import admin

from .models import ScreeningReportRecord


@admin.register(ScreeningReportRecord)
class ScreeningReportRecordAdmin(admin.ModelAdmin):
    list_display = ('report_id', 'screening', 'version', 'report_format', 'risk_index', 'risk_classification', 'created_at')
    list_filter = ('report_format', 'risk_classification', 'assessment_status')
    search_fields = ('report_id', 'screening__case_number')
    readonly_fields = ('created_at',)
