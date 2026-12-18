"""Serializers for document validation findings."""

from rest_framework import serializers

from apps.validation.models import DocumentValidationResult, ValidationStatus


class DocumentValidationResultSerializer(serializers.ModelSerializer):
    class Meta:
        model = DocumentValidationResult
        fields = (
            'id',
            'document_id',
            'ocr_result_id',
            'screening_id',
            'version',
            'rule_id',
            'rule_label',
            'validation_status',
            'severity',
            'explanation',
            'related_field',
            'evidence',
            'created_at',
        )
        read_only_fields = fields


def summarize_validation_results(results: list[DocumentValidationResult]) -> dict:
    counts = {
        'total': len(results),
        'pass': 0,
        'fail': 0,
        'warning': 0,
        'needs_review': 0,
        'not_applicable': 0,
    }
    for item in results:
        st = item.validation_status
        if st == ValidationStatus.PASS:
            counts['pass'] += 1
        elif st == ValidationStatus.FAIL:
            counts['fail'] += 1
        elif st == ValidationStatus.WARNING:
            counts['warning'] += 1
        elif st == ValidationStatus.NEEDS_REVIEW:
            counts['needs_review'] += 1
        elif st == ValidationStatus.NOT_APPLICABLE:
            counts['not_applicable'] += 1
    return counts
