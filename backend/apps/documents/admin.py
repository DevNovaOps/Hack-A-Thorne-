from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ('original_filename', 'document_type', 'user', 'mime_type', 'file_size', 'upload_status', 'created_at')
    list_filter = ('document_type', 'upload_status', 'mime_type', 'created_at')
    search_fields = ('original_filename', 'document_number', 'user__email', 'stored_filename')
    readonly_fields = ('id', 'stored_filename', 'file_path', 'file_size', 'mime_type', 'created_at', 'updated_at')
