"""Serializers for forensic analyses and findings."""

from rest_framework import serializers

from apps.forensics.models import ForensicAnalysis, ForensicFinding


class ForensicFindingSerializer(serializers.ModelSerializer):
    class Meta:
        model = ForensicFinding
        fields = (
            'id',
            'analysis_id',
            'detection_type',
            'status',
            'severity',
            'title',
            'confidence',
            'description',
            'algorithm_output',
            'evidence_reference',
            'bounding_box',
            'created_at',
        )
        read_only_fields = fields


class ForensicAnalysisSerializer(serializers.ModelSerializer):
    findings = ForensicFindingSerializer(many=True, read_only=True)
    evidence_urls = serializers.SerializerMethodField()

    class Meta:
        model = ForensicAnalysis
        fields = (
            'id',
            'document_id',
            'screening_id',
            'ocr_result_id',
            'version',
            'status',
            'engine_version',
            'summary',
            'evidence_urls',
            'duration_ms',
            'error_message',
            'started_at',
            'completed_at',
            'created_at',
            'findings',
        )
        read_only_fields = fields

    def get_evidence_urls(self, obj: ForensicAnalysis) -> dict:
        paths = obj.evidence_paths or {}
        return {
            key: f'/api/forensics/analyses/{obj.id}/evidence/{key}/'
            for key in paths.keys()
        }


class ForensicAnalysisSummarySerializer(serializers.ModelSerializer):
    evidence_urls = serializers.SerializerMethodField()

    class Meta:
        model = ForensicAnalysis
        fields = (
            'id',
            'document_id',
            'version',
            'status',
            'engine_version',
            'summary',
            'evidence_urls',
            'duration_ms',
            'started_at',
            'completed_at',
            'created_at',
        )
        read_only_fields = fields

    def get_evidence_urls(self, obj: ForensicAnalysis) -> dict:
        paths = obj.evidence_paths or {}
        return {
            key: f'/api/forensics/analyses/{obj.id}/evidence/{key}/'
            for key in paths.keys()
        }
