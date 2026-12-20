from django.contrib import admin

from .models import AIForensicAnalysis, ForensicAnalysis, ForensicFinding


class ForensicFindingInline(admin.TabularInline):
    model = ForensicFinding
    extra = 0
    readonly_fields = ('detection_type', 'status', 'severity', 'title', 'confidence', 'evidence_reference', 'created_at')


@admin.register(ForensicAnalysis)
class ForensicAnalysisAdmin(admin.ModelAdmin):
    list_display = ('id', 'document', 'version', 'status', 'engine_version', 'duration_ms', 'created_at')
    list_filter = ('status', 'engine_version')
    readonly_fields = ('id', 'created_at', 'started_at', 'completed_at')
    inlines = [ForensicFindingInline]


@admin.register(ForensicFinding)
class ForensicFindingAdmin(admin.ModelAdmin):
    list_display = ('id', 'analysis', 'detection_type', 'status', 'severity', 'title', 'created_at')
    list_filter = ('detection_type', 'status', 'severity')
    readonly_fields = ('id', 'created_at')


@admin.register(AIForensicAnalysis)
class AIForensicAnalysisAdmin(admin.ModelAdmin):
    list_display = ('id', 'document', 'page_num', 'model_name', 'version', 'status', 'assessment', 'device', 'inference_time_ms', 'created_at')
    list_filter = ('model_name', 'status', 'assessment', 'device')
    readonly_fields = ('id', 'created_at')
