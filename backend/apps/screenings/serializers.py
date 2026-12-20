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
    """Detailed representation of a screening case with nested document metadata and real module enrichments."""

    document = DocumentSerializer(read_only=True)
    officer_name = serializers.CharField(source='user.full_name', read_only=True)
    officer_email = serializers.EmailField(source='user.email', read_only=True)
    subject_name = serializers.SerializerMethodField()
    masked_document_number = serializers.SerializerMethodField()
    effective_document_type = serializers.SerializerMethodField()
    nationality = serializers.SerializerMethodField()
    date_of_birth = serializers.SerializerMethodField()
    sex = serializers.SerializerMethodField()
    expiry_date = serializers.SerializerMethodField()
    photo_source = serializers.SerializerMethodField()
    photo_url = serializers.SerializerMethodField()
    selfie_available = serializers.SerializerMethodField()
    risk_index = serializers.SerializerMethodField()
    risk_classification = serializers.SerializerMethodField()
    risk_assessment_status = serializers.SerializerMethodField()
    risk_version = serializers.SerializerMethodField()
    risk_scoring_version = serializers.SerializerMethodField()
    evidence_coverage = serializers.SerializerMethodField()
    officer_decision = serializers.SerializerMethodField()
    biometric_decision = serializers.SerializerMethodField()
    watchlist_match_count = serializers.SerializerMethodField()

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
            'subject_name',
            'masked_document_number',
            'effective_document_type',
            'nationality',
            'date_of_birth',
            'sex',
            'expiry_date',
            'photo_source',
            'photo_url',
            'selfie_available',
            'risk_index',
            'risk_classification',
            'risk_assessment_status',
            'risk_version',
            'risk_scoring_version',
            'evidence_coverage',
            'officer_decision',
            'biometric_decision',
            'watchlist_match_count',
            'document',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields

    def _enrich(self, obj: Screening) -> dict:
        enrich_map = self.context.get('enrichments') or {}
        if str(obj.id) in enrich_map:
            return enrich_map[str(obj.id)]
        return {}

    def get_subject_name(self, obj):
        return self._enrich(obj).get('subject_name', '')

    def get_masked_document_number(self, obj):
        return self._enrich(obj).get('masked_document_number', '')

    def get_effective_document_type(self, obj):
        return self._enrich(obj).get('effective_document_type', obj.document.document_type if obj.document else 'OTHER')

    def get_nationality(self, obj):
        return self._enrich(obj).get('nationality', '')

    def get_date_of_birth(self, obj):
        return self._enrich(obj).get('date_of_birth', '')

    def get_sex(self, obj):
        return self._enrich(obj).get('sex', '')

    def get_expiry_date(self, obj):
        return self._enrich(obj).get('expiry_date', '')

    def get_photo_source(self, obj):
        return self._enrich(obj).get('photo_source', 'NONE')

    def get_photo_url(self, obj):
        return self._enrich(obj).get('photo_url')

    def get_selfie_available(self, obj):
        return bool(self._enrich(obj).get('selfie_available', False))

    def get_risk_index(self, obj):
        return self._enrich(obj).get('risk_index')

    def get_risk_classification(self, obj):
        return self._enrich(obj).get('risk_classification', 'NOT_CALCULATED')

    def get_risk_assessment_status(self, obj):
        return self._enrich(obj).get('risk_assessment_status', 'NOT_CALCULATED')

    def get_risk_version(self, obj):
        return self._enrich(obj).get('risk_version')

    def get_risk_scoring_version(self, obj):
        return self._enrich(obj).get('risk_scoring_version', '')

    def get_evidence_coverage(self, obj):
        return self._enrich(obj).get('evidence_coverage', 0.0)

    def get_officer_decision(self, obj):
        return self._enrich(obj).get('officer_decision', 'PENDING')

    def get_biometric_decision(self, obj):
        return self._enrich(obj).get('biometric_decision', 'NOT_STARTED')

    def get_watchlist_match_count(self, obj):
        return int(self._enrich(obj).get('watchlist_match_count', 0))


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
