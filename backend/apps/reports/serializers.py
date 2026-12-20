"""Serializers for ScreeningReportRecord metadata history."""

from rest_framework import serializers

from apps.risk_assessment.services.configuration import SCORING_VERSION

from .models import ScreeningReportRecord
from .services.masking import safe_filename_token


class ScreeningReportRecordSerializer(serializers.ModelSerializer):
    risk_index = serializers.SerializerMethodField()
    evidence_coverage = serializers.SerializerMethodField()
    download_url = serializers.SerializerMethodField()
    filename = serializers.SerializerMethodField()
    is_outdated_methodology = serializers.SerializerMethodField()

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
            'scoring_version',
            'is_outdated_methodology',
            'pdf_sha256',
            'source_updated_at',
            'filename',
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

    def get_filename(self, obj: ScreeningReportRecord) -> str:
        case_num = obj.screening.case_number if obj.screening_id and obj.screening else 'SCREENING'
        ext = 'json' if obj.report_format == 'JSON' else 'pdf'
        return f'VeriShield_Screening_Report_{safe_filename_token(case_num, "SCREENING")}_v{obj.version}.{ext}'

    def get_is_outdated_methodology(self, obj: ScreeningReportRecord) -> bool:
        return bool(obj.scoring_version and obj.scoring_version != SCORING_VERSION)
