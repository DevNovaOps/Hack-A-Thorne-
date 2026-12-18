"""Serializers for screening cases and case retrieval APIs."""

from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from apps.documents.models import Document
from apps.documents.serializers import DocumentSerializer

from .models import Screening, ScreeningStatus, generate_case_number

ACTIVE_SCREENING_STATUSES = [
    ScreeningStatus.PENDING,
    ScreeningStatus.QUEUED,
    ScreeningStatus.PROCESSING,
]


class ScreeningSerializer(serializers.ModelSerializer):
    """Detailed representation of a screening case with nested document metadata."""

    document = DocumentSerializer(read_only=True)
    officer_name = serializers.CharField(source='user.full_name', read_only=True)
    officer_email = serializers.EmailField(source='user.email', read_only=True)

    class Meta:
        model = Screening
        fields = (
            'id',
            'case_number',
            'screening_type',
            'remarks',
            'screening_status',
            'risk_score',
            'officer_name',
            'officer_email',
            'document',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields


class ScreeningCreateSerializer(serializers.Serializer):
    """Validate screening creation against an owned uploaded document."""

    document_id = serializers.UUIDField()
    case_number = serializers.CharField(max_length=40, required=False, allow_blank=True)
    screening_type = serializers.CharField(
        max_length=120,
        required=False,
        allow_blank=True,
        default='Identity & Document Screening',
    )
    remarks = serializers.CharField(required=False, allow_blank=True, default='')

    def validate_case_number(self, value):
        cleaned = value.strip()
        if cleaned and Screening.objects.filter(case_number=cleaned).exists():
            raise serializers.ValidationError('A screening case with this case number already exists.')
        return cleaned

    def validate(self, attrs):
        request = self.context['request']
        doc_id = attrs['document_id']

        try:
            document = Document.objects.get(pk=doc_id)
        except Document.DoesNotExist as exc:
            raise serializers.ValidationError({'document_id': 'Referenced document does not exist.'}) from exc

        if document.user_id != request.user.id:
            raise PermissionDenied('You do not have permission to screen this document.')

        if Screening.objects.filter(document=document, screening_status__in=ACTIVE_SCREENING_STATUSES).exists():
            raise serializers.ValidationError(
                {'document_id': 'An active screening case already exists for this document.'}
            )

        attrs['document'] = document
        return attrs

    def create(self, validated_data):
        user = self.context['request'].user
        case_number = (validated_data.get('case_number') or '').strip() or generate_case_number()
        return Screening.objects.create(
            user=user,
            document=validated_data['document'],
            case_number=case_number,
            screening_type=(validated_data.get('screening_type') or 'Identity & Document Screening').strip(),
            remarks=(validated_data.get('remarks') or '').strip(),
            screening_status=ScreeningStatus.PENDING,
            risk_score=None,
        )


class ScreeningStatusUpdateSerializer(serializers.ModelSerializer):
    """Validate screening status or remarks updates."""

    class Meta:
        model = Screening
        fields = ('screening_status', 'remarks')

    def validate_screening_status(self, value):
        if value not in ScreeningStatus.values:
            raise serializers.ValidationError('Invalid screening status.')
        return value
