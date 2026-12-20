"""Serializers for forensic analyses and findings."""

from rest_framework import serializers

from apps.forensics.models import AIForensicAnalysis, ForensicAnalysis, ForensicFinding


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


class AIForensicAnalysisSerializer(serializers.ModelSerializer):
    evidence_urls = serializers.SerializerMethodField()
    manipulation_score = serializers.SerializerMethodField()

    class Meta:
        model = AIForensicAnalysis
        fields = (
            'id',
            'document_id',
            'screening_id',
            'version',
            'page_num',
            'input_source_type',
            'model_name',
            'model_version',
            'checkpoint_identifier',
            'device',
            'status',
            'assessment',
            'manipulation_score',
            'inference_time_ms',
            'regions',
            'evidence_urls',
            'raw_metadata',
            'error_message',
            'created_at',
        )
        read_only_fields = fields

    def get_manipulation_score(self, obj: AIForensicAnalysis):
        return float(obj.manipulation_score) if obj.manipulation_score is not None else None

    def get_evidence_urls(self, obj: AIForensicAnalysis) -> dict:
        urls = {}
        if obj.localization_artifact_path:
            urls['localization'] = f'/api/forensics/ai-analyses/{obj.id}/evidence/?kind=localization'
        if obj.reliability_artifact_path:
            urls['reliability'] = f'/api/forensics/ai-analyses/{obj.id}/evidence/?kind=reliability'
        return urls
