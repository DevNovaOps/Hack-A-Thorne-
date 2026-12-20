"""Serializers for ScreeningReportRecord metadata history."""

from rest_framework import serializers

from .models import ScreeningReportRecord


class ScreeningReportRecordSerializer(serializers.ModelSerializer):
    risk_index = serializers.SerializerMethodField()
    evidence_coverage = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()

    class Meta:
        model = ScreeningReportRecord
        fields = (
            'id',
            'report_id',
            'screening_id',
            'document_id',
            'version',
            'report_format',
            'risk_assessment_id',
            'risk_assessment_version',
            'risk_index',
            'risk_classification',
            'assessment_status',
            'evidence_coverage',
            'download_url',
            'created_at',
        )
        read_only_fields = fields

    def get_risk_index(self, obj: ScreeningReportRecord):
        return float(obj.risk_index) if obj.risk_index is not None else None

    def get_evidence_coverage(self, obj: ScreeningReportRecord) -> float:
        return float(obj.evidence_coverage)

    def get_download_url(self, obj: ScreeningReportRecord) -> str:
        return f'/api/reports/{obj.id}/download/'
