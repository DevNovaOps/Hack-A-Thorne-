from django.contrib import admin

from .models import ExtractedField, OCRJob, OCRResult


@admin.register(OCRJob)
class OCRJobAdmin(admin.ModelAdmin):
    list_display = ('id', 'document', 'version', 'status', 'engine_name', 'page_count', 'duration_ms', 'created_at')
    list_filter = ('status', 'engine_name', 'created_at')
    readonly_fields = ('id', 'created_at', 'started_at', 'completed_at')


@admin.register(OCRResult)
class OCRResultAdmin(admin.ModelAdmin):
    list_display = ('id', 'job', 'detected_document_type', 'classification_status', 'average_confidence', 'mrz_detected')
    list_filter = ('detected_document_type', 'classification_status', 'mrz_detected')


@admin.register(ExtractedField)
class ExtractedFieldAdmin(admin.ModelAdmin):
    list_display = ('field_name', 'extraction_status', 'validation_status', 'confidence', 'source_page', 'is_manually_edited')
    list_filter = ('extraction_status', 'validation_status', 'is_manually_edited')
