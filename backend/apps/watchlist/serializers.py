"""DRF serializers for Watchlist CRUD and screening cross-check matches (never exposes raw document numbers)."""

from rest_framework import serializers

from .models import (
    WatchlistEntry,
    WatchlistMatch,
    WatchlistMatchReviewStatus,
    WatchlistSeverity,
    WatchlistStatus,
)
from .services import hash_document_number, mask_watchlist_doc_number, normalize_name


class WatchlistEntrySerializer(serializers.ModelSerializer):
    created_by_name = serializers.SerializerMethodField()
    updated_by_name = serializers.SerializerMethodField()
    match_count = serializers.SerializerMethodField()

    class Meta:
        model = WatchlistEntry
        fields = (
            'id',
            'watchlist_id',
            'subject_name',
            'document_type',
            'document_number_masked',
            'reason',
            'severity',
            'status',
            'supporting_reference',
            'created_by_name',
            'updated_by_name',
            'match_count',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields

    def get_created_by_name(self, obj: WatchlistEntry) -> str:
        return obj.created_by.full_name if obj.created_by_id and obj.created_by else 'Officer'

    def get_updated_by_name(self, obj: WatchlistEntry) -> str:
        return obj.updated_by.full_name if obj.updated_by_id and obj.updated_by else 'Officer'

    def get_match_count(self, obj: WatchlistEntry) -> int:
        return obj.screening_matches.count()


class WatchlistEntryWriteSerializer(serializers.Serializer):
    subject_name = serializers.CharField(max_length=200, required=True, allow_blank=False)
    document_number = serializers.CharField(max_length=64, required=False, allow_blank=True, default='')
    document_type = serializers.CharField(max_length=32, required=False, allow_blank=True, default='PASSPORT')
    reason = serializers.CharField(max_length=1500, required=True, allow_blank=False)
    severity = serializers.ChoiceField(choices=WatchlistSeverity.choices, default=WatchlistSeverity.HIGH)
    status = serializers.ChoiceField(choices=WatchlistStatus.choices, default=WatchlistStatus.ACTIVE, required=False)
    supporting_reference = serializers.CharField(max_length=255, required=False, allow_blank=True, default='')

    def validate_subject_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Subject full name is required.')
        return cleaned.upper()

    def validate_reason(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError('Alert reason is required.')
        return cleaned

    def create(self, validated_data):
        user = self.context['request'].user
        raw_doc = validated_data.get('document_number', '').strip()
        return WatchlistEntry.objects.create(
            user=user,
            subject_name=validated_data['subject_name'],
            normalized_name=normalize_name(validated_data['subject_name']),
            document_type=(validated_data.get('document_type') or 'PASSPORT').strip().upper(),
            document_number_masked=mask_watchlist_doc_number(raw_doc),
            document_number_hash=hash_document_number(raw_doc),
            reason=validated_data['reason'],
            severity=validated_data['severity'],
            status=validated_data.get('status') or WatchlistStatus.ACTIVE,
            supporting_reference=(validated_data.get('supporting_reference') or '').strip(),
            created_by=user,
            updated_by=user,
        )

    def update(self, instance: WatchlistEntry, validated_data):
        user = self.context['request'].user
        if 'subject_name' in validated_data:
            instance.subject_name = validated_data['subject_name']
            instance.normalized_name = normalize_name(validated_data['subject_name'])
        if 'document_number' in validated_data:
            raw_doc = (validated_data.get('document_number') or '').strip()
            if raw_doc:
                instance.document_number_masked = mask_watchlist_doc_number(raw_doc)
                instance.document_number_hash = hash_document_number(raw_doc)
        if 'document_type' in validated_data:
            instance.document_type = (validated_data.get('document_type') or 'PASSPORT').strip().upper()
        if 'reason' in validated_data:
            instance.reason = validated_data['reason']
        if 'severity' in validated_data:
            instance.severity = validated_data['severity']
        if 'status' in validated_data:
            instance.status = validated_data['status']
        if 'supporting_reference' in validated_data:
            instance.supporting_reference = (validated_data.get('supporting_reference') or '').strip()
        instance.updated_by = user
        instance.save()
        return instance


class WatchlistStatusSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=WatchlistStatus.choices)


class WatchlistMatchSerializer(serializers.ModelSerializer):
    watchlist_id = serializers.CharField(source='watchlist_entry.watchlist_id', read_only=True)
    subject_name = serializers.CharField(source='watchlist_entry.subject_name', read_only=True)
    document_number_masked = serializers.CharField(source='watchlist_entry.document_number_masked', read_only=True)
    severity = serializers.CharField(source='watchlist_entry.severity', read_only=True)
    reason = serializers.CharField(source='watchlist_entry.reason', read_only=True)
    similarity_score = serializers.SerializerMethodField()
    reviewed_by_name = serializers.SerializerMethodField()

    class Meta:
        model = WatchlistMatch
        fields = (
            'id',
            'screening_id',
            'watchlist_entry_id',
            'watchlist_id',
            'subject_name',
            'document_number_masked',
            'severity',
            'reason',
            'match_type',
            'matched_field',
            'similarity_score',
            'explanation',
            'review_status',
            'review_notes',
            'reviewed_by_name',
            'reviewed_at',
            'created_at',
        )
        read_only_fields = fields

    def get_similarity_score(self, obj: WatchlistMatch) -> float:
        return float(obj.similarity_score)

    def get_reviewed_by_name(self, obj: WatchlistMatch):
        return obj.reviewed_by.full_name if obj.reviewed_by_id and obj.reviewed_by else None


class WatchlistMatchReviewSerializer(serializers.Serializer):
    review_status = serializers.ChoiceField(
        choices=[
            WatchlistMatchReviewStatus.CONFIRMED,
            WatchlistMatchReviewStatus.DISMISSED,
        ]
    )
    notes = serializers.CharField(max_length=1000, required=True, allow_blank=False)
