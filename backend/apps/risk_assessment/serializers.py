"""Serializers for Phase 6 risk assessment APIs (zero raw embeddings or unnecessary PII)."""

from rest_framework import serializers

from .models import OfficerRiskDecision, RiskAssessment, RiskAssessmentFinding
from .services.configuration import SCORING_VERSION


class RiskAssessmentFindingSerializer(serializers.ModelSerializer):
    risk_contribution = serializers.SerializerMethodField()

    class Meta:
        model = RiskAssessmentFinding
        fields = (
            'id',
            'dedup_key',
            'source_module',
            'source_record_id',
            'source_route',
            'title',
            'severity',
            'risk_contribution',
            'explanation',
            'evidence_reference',
            'review_recommendation',
            'metadata',
            'created_at',
        )
        read_only_fields = fields

    def get_risk_contribution(self, obj: RiskAssessmentFinding) -> float:
        return float(obj.risk_contribution)


class RiskAssessmentSerializer(serializers.ModelSerializer):
    risk_index = serializers.SerializerMethodField()
    evidence_coverage = serializers.SerializerMethodField()
    reviewed_by_id = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()
    reviewed_by_email = serializers.SerializerMethodField()
    findings = RiskAssessmentFindingSerializer(many=True, read_only=True)
    case_number = serializers.SerializerMethodField()
    is_outdated_methodology = serializers.SerializerMethodField()
    current_scoring_version = serializers.SerializerMethodField()
    is_stale = serializers.SerializerMethodField()

    class Meta:
        model = RiskAssessment
        fields = (
            'id',
            'screening_id',
            'case_number',
            'document_id',
            'version',
            'risk_index',
            'risk_classification',
            'assessment_status',
            'evidence_coverage',
            'scoring_version',
            'current_scoring_version',
            'is_outdated_methodology',
            'is_stale',
            'component_breakdown',
            'evidence_summary',
            'source_references',
            'explanation',
            'recommendation',
            'recommendation_explanation',
            'disclaimer',
            'officer_review_decision',
            'officer_review_notes',
            'reviewed_by_id',
            'reviewed_by_name',
            'reviewed_by_email',
            'reviewed_at',
            'findings',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields

    def get_risk_index(self, obj: RiskAssessment):
        return float(obj.risk_index) if obj.risk_index is not None else None

    def get_evidence_coverage(self, obj: RiskAssessment) -> float:
        return float(obj.evidence_coverage)

    def get_reviewed_by_id(self, obj: RiskAssessment):
        return str(obj.reviewed_by_id) if obj.reviewed_by_id else None

    def get_reviewed_by_name(self, obj: RiskAssessment):
        return obj.reviewed_by.full_name if obj.reviewed_by_id and obj.reviewed_by else None

    def get_reviewed_by_email(self, obj: RiskAssessment):
        return obj.reviewed_by.email if obj.reviewed_by_id and obj.reviewed_by else None

    def get_case_number(self, obj: RiskAssessment):
        return obj.screening.case_number if obj.screening_id and obj.screening else None

    def get_is_outdated_methodology(self, obj: RiskAssessment) -> bool:
        return obj.scoring_version != SCORING_VERSION

    def get_current_scoring_version(self, obj: RiskAssessment) -> str:
        return SCORING_VERSION

    def get_is_stale(self, obj: RiskAssessment) -> bool:
        if obj.scoring_version != SCORING_VERSION:
            return True
        from apps.risk_assessment.services.evidence_collector import collect_screening_evidence
        bundle = collect_screening_evidence(obj.screening)
        timestamps = [
            getattr(bundle.ocr_result, 'created_at', None),
            bundle.validation_results[0].created_at if bundle.validation_results else None,
            getattr(bundle.forensic_analysis, 'completed_at', None) or getattr(bundle.forensic_analysis, 'created_at', None),
            getattr(bundle.ai_forensic_analysis, 'created_at', None),
            getattr(bundle.face_verification, 'updated_at', None) or getattr(bundle.face_verification, 'created_at', None),
        ]
        latest = max((t for t in timestamps if t is not None), default=None)
        return bool(latest is not None and latest > obj.created_at)


class RiskAssessmentSummarySerializer(RiskAssessmentSerializer):
    """Lightweight summary for historical version listings."""

    finding_count = serializers.SerializerMethodField()

    class Meta(RiskAssessmentSerializer.Meta):
        fields = tuple(f for f in RiskAssessmentSerializer.Meta.fields if f != 'findings') + ('finding_count',)
        read_only_fields = fields

    def get_finding_count(self, obj: RiskAssessment) -> int:
        return obj.findings.count()

    def get_is_stale(self, obj: RiskAssessment) -> bool:
        return obj.scoring_version != SCORING_VERSION


class RiskAssessmentReviewSerializer(serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            OfficerRiskDecision.APPROVED,
            OfficerRiskDecision.ESCALATED,
            OfficerRiskDecision.REJECTED,
        ]
    )
    notes = serializers.CharField(max_length=1500, required=True, allow_blank=False)

    def validate_notes(self, value: str) -> str:
        cleaned = (value or '').strip()
        if not cleaned:
            raise serializers.ValidationError('Written review notes are required for officer risk decisions.')
        return cleaned
