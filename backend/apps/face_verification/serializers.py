"""Serializers for face verification APIs (never expose storage paths or raw embeddings)."""

from rest_framework import serializers

from .models import FaceVerification, OfficerReviewDecision


class FaceVerificationSerializer(serializers.ModelSerializer):
    similarity_score = serializers.SerializerMethodField()
    selfie_preview_url = serializers.SerializerMethodField()
    reviewed_by_id = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()
    reviewed_by_email = serializers.SerializerMethodField()

    class Meta:
        model = FaceVerification
        fields = (
            'id',
            'screening_id',
            'document_id',
            'version',
            'source_page',
            'capture_source',
            'consent_given',
            'consent_timestamp',
            'verification_status',
            'model_name',
            'model_version',
            'detector_model',
            'similarity_metric',
            'similarity_score',
            'threshold_version',
            'threshold_calibrated',
            'document_face',
            'selfie_face',
            'document_quality',
            'selfie_quality',
            'liveness_status',
            'liveness_details',
            'stages',
            'explanation',
            'probability_disclaimer',
            'error_message',
            'processing_time_ms',
            'manual_review_required',
            'officer_review_decision',
            'officer_review_notes',
            'reviewed_by_id',
            'reviewed_by_name',
            'reviewed_by_email',
            'reviewed_at',
            'selfie_preview_url',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields

    def get_similarity_score(self, obj: FaceVerification):
        return float(obj.similarity_score) if obj.similarity_score is not None else None

    def get_selfie_preview_url(self, obj: FaceVerification):
        if not obj.selfie_storage_path:
            return None
        return f'/api/face-verification/{obj.id}/selfie/'

    def get_reviewed_by_id(self, obj: FaceVerification):
        return str(obj.reviewed_by_id) if obj.reviewed_by_id else None

    def get_reviewed_by_name(self, obj: FaceVerification):
        return obj.reviewed_by.full_name if obj.reviewed_by_id and obj.reviewed_by else None

    def get_reviewed_by_email(self, obj: FaceVerification):
        return obj.reviewed_by.email if obj.reviewed_by_id and obj.reviewed_by else None


class FaceVerificationReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            OfficerReviewDecision.APPROVED,
            OfficerReviewDecision.REJECTED,
            OfficerReviewDecision.ESCALATED,
        ]
    )
    notes = serializers.CharField(max_length=1500, required=False, allow_blank=True, default='')
