from django.contrib import admin

from .models import DocumentValidationResult


@admin.register(DocumentValidationResult)
class DocumentValidationResultAdmin(admin.ModelAdmin):
    list_display = ('rule_id', 'document', 'version', 'validation_status', 'severity', 'related_field', 'created_at')
    list_filter = ('validation_status', 'severity', 'rule_id')
