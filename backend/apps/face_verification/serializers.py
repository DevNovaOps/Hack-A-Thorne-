"""Serializers for face verification APIs (never expose storage paths or raw embeddings)."""

from rest_framework import serializers

from .models import FaceVerification, OfficerReviewDecision


class FaceVerificationSerializer(serializers.ModelSerializer):
    similarity_score = serializers.SerializerMethodField()
    selfie_preview_url = serializers.SerializerMethodField()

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


class FaceVerificationReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            OfficerReviewDecision.APPROVED,
            OfficerReviewDecision.REJECTED,
            OfficerReviewDecision.ESCALATED,
        ]
    )
    notes = serializers.CharField(max_length=1500, required=False, allow_blank=True, default='')
