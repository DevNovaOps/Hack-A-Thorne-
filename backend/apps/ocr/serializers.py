"""Serializers for OCR jobs, results, and extracted document fields."""

from rest_framework import serializers

from apps.ocr.models import ExtractedField, OCRJob, OCRResult


class ExtractedFieldSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExtractedField
        fields = (
            'id',
            'field_name',
            'field_label',
            'extracted_value',
            'normalized_value',
            'transliterated_value',
            'translated_value',
            'source_language',
            'confidence',
            'field_confidence',
            'source_page',
            'bounding_box',
            'extraction_status',
            'validation_status',
            'is_manually_edited',
            'updated_at',
        )
        read_only_fields = fields


class OCRJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = OCRJob
        fields = (
            'id',
            'document_id',
            'screening_id',
            'version',
            'status',
            'engine_name',
            'engine_version',
            'model_version',
            'selected_backend',
            'page_count',
            'duration_ms',
            'error_message',
            'created_at',
            'started_at',
            'completed_at',
        )
        read_only_fields = fields


class OCRResultSerializer(serializers.ModelSerializer):
    job = OCRJobSerializer(read_only=True)
    fields = ExtractedFieldSerializer(many=True, read_only=True)

    class Meta:
        model = OCRResult
        fields = (
            'id',
            'document_id',
            'job',
            'raw_text',
            'pages_data',
            'average_confidence',
            'field_extraction_confidence',
            'detected_language',
            'detected_language_name',
            'detected_languages',
            'detected_script',
            'detected_scripts',
            'language_confidence',
            'is_mixed_language',
            'is_rtl',
            'language_details',
            'detected_document_type',
            'document_subtype',
            'classification_confidence',
            'classification_status',
            'mrz_detected',
            'mrz_data',
            'fields',
            'created_at',
        )
        read_only_fields = fields


class ExtractedFieldBulkUpdateSerializer(serializers.Serializer):
    """Allow authenticated owner to correct/edit extracted OCR fields."""

    fields = serializers.ListField(
        child=serializers.DictField(),
        allow_empty=False,
    )
