from django.contrib import admin

from .models import RiskAssessment, RiskAssessmentFinding


@admin.register(RiskAssessment)
class RiskAssessmentAdmin(admin.ModelAdmin):
    list_display = ('id', 'screening', 'version', 'risk_index', 'risk_classification', 'assessment_status', 'evidence_coverage', 'officer_review_decision', 'created_at')
    list_filter = ('risk_classification', 'assessment_status', 'officer_review_decision', 'scoring_version')
    search_fields = ('screening__case_number', 'document__original_filename')
    readonly_fields = ('created_at', 'updated_at')


@admin.register(RiskAssessmentFinding)
class RiskAssessmentFindingAdmin(admin.ModelAdmin):
    list_display = ('title', 'assessment', 'source_module', 'severity', 'risk_contribution', 'created_at')
    list_filter = ('source_module', 'severity')
    search_fields = ('title', 'dedup_key', 'evidence_reference')
