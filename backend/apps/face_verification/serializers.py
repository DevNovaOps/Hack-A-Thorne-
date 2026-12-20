"""Serializers for face verification APIs (never expose storage paths or raw embeddings)."""

from rest_framework import serializers

from .models import FaceVerification, OfficerReviewDecision
from .presentation import build_presentation


class FaceVerificationSerializer(serializers.ModelSerializer):
    similarity_score = serializers.SerializerMethodField()
    selfie_preview_url = serializers.SerializerMethodField()
    reviewed_by_id = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()
    reviewed_by_email = serializers.SerializerMethodField()
    assessment_status = serializers.SerializerMethodField()
    assessment_explanation = serializers.SerializerMethodField()
    similarity_interpretation = serializers.SerializerMethodField()
    calibration_status = serializers.SerializerMethodField()
    match_threshold = serializers.SerializerMethodField()
    no_match_threshold = serializers.SerializerMethodField()
    decision_label = serializers.SerializerMethodField()
    image_quality_summary = serializers.SerializerMethodField()
    document_quality_tier = serializers.SerializerMethodField()
    document_quality_label = serializers.SerializerMethodField()
    selfie_quality_tier = serializers.SerializerMethodField()
    selfie_quality_label = serializers.SerializerMethodField()
    liveness_display_status = serializers.SerializerMethodField()
    liveness_display_explanation = serializers.SerializerMethodField()
    requires_override_reason = serializers.SerializerMethodField()
    pipeline_stages = serializers.SerializerMethodField()
    pipeline_summary = serializers.SerializerMethodField()
    probability_disclaimer = serializers.SerializerMethodField()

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
            'assessment_status',
            'assessment_explanation',
            'model_name',
            'model_version',
            'detector_model',
            'similarity_metric',
            'similarity_score',
            'similarity_interpretation',
            'threshold_version',
            'threshold_calibrated',
            'calibration_status',
            'match_threshold',
            'no_match_threshold',
            'decision_label',
            'image_quality_summary',
            'document_quality_tier',
            'document_quality_label',
            'selfie_quality_tier',
            'selfie_quality_label',
            'document_face',
            'selfie_face',
            'document_quality',
            'selfie_quality',
            'liveness_status',
            'liveness_display_status',
            'liveness_display_explanation',
            'liveness_details',
            'stages',
            'pipeline_stages',
            'pipeline_summary',
            'explanation',
            'probability_disclaimer',
            'error_message',
            'processing_time_ms',
            'manual_review_required',
            'requires_override_reason',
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

    def _presentation(self, obj: FaceVerification) -> dict:
        cache = self.context.setdefault('_presentation_cache', {})
        key = str(obj.id)
        if key not in cache:
            cache[key] = build_presentation(obj)
        return cache[key]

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

    def get_assessment_status(self, obj: FaceVerification):
        return self._presentation(obj)['assessment_status']

    def get_assessment_explanation(self, obj: FaceVerification):
        return self._presentation(obj)['assessment_explanation']

    def get_similarity_interpretation(self, obj: FaceVerification):
        return self._presentation(obj)['similarity_interpretation']

    def get_calibration_status(self, obj: FaceVerification):
        return self._presentation(obj)['calibration_status']

    def get_match_threshold(self, obj: FaceVerification):
        return self._presentation(obj)['match_threshold']

    def get_no_match_threshold(self, obj: FaceVerification):
        return self._presentation(obj)['no_match_threshold']

    def get_decision_label(self, obj: FaceVerification):
        return self._presentation(obj)['decision_label']

    def get_image_quality_summary(self, obj: FaceVerification):
        return self._presentation(obj)['image_quality_summary']

    def get_document_quality_tier(self, obj: FaceVerification):
        return self._presentation(obj)['document_quality_tier']

    def get_document_quality_label(self, obj: FaceVerification):
        return self._presentation(obj)['document_quality_label']

    def get_selfie_quality_tier(self, obj: FaceVerification):
        return self._presentation(obj)['selfie_quality_tier']

    def get_selfie_quality_label(self, obj: FaceVerification):
        return self._presentation(obj)['selfie_quality_label']

    def get_liveness_display_status(self, obj: FaceVerification):
        return self._presentation(obj)['liveness_display_status']

    def get_liveness_display_explanation(self, obj: FaceVerification):
        return self._presentation(obj)['liveness_display_explanation']

    def get_requires_override_reason(self, obj: FaceVerification):
        return self._presentation(obj)['requires_override_reason']

    def get_pipeline_stages(self, obj: FaceVerification):
        return self._presentation(obj)['pipeline_stages']

    def get_pipeline_summary(self, obj: FaceVerification):
        return self._presentation(obj)['pipeline_summary']

    def get_probability_disclaimer(self, obj: FaceVerification):
        return self._presentation(obj)['probability_disclaimer']


class FaceVerificationReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            OfficerReviewDecision.APPROVED,
            OfficerReviewDecision.REJECTED,
            OfficerReviewDecision.ESCALATED,
        ]
    )
    notes = serializers.CharField(max_length=1500, required=False, allow_blank=True, default='')
