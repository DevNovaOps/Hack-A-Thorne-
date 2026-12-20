from django.contrib import admin

from .models import FaceVerification


@admin.register(FaceVerification)
class FaceVerificationAdmin(admin.ModelAdmin):
    list_display = (
        'id',
        'screening',
        'version',
        'verification_status',
        'liveness_status',
        'similarity_score',
        'officer_review_decision',
        'processing_time_ms',
        'created_at',
    )
    list_filter = ('verification_status', 'liveness_status', 'capture_source', 'officer_review_decision')
    readonly_fields = ('id', 'created_at', 'updated_at', 'consent_timestamp', 'reviewed_at')
