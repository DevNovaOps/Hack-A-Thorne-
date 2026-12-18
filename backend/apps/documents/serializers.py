"""Serializers for private document upload and metadata retrieval."""

from rest_framework import serializers

from .models import Document, DocumentType, DocumentUploadStatus
from .storage import private_document_storage
from .validators import validate_uploaded_document

DOCUMENT_TYPE_ALIASES = {
    'PASSPORT': DocumentType.PASSPORT,
    'VISA': DocumentType.VISA,
    'NATIONAL_ID': DocumentType.NATIONAL_ID,
    'NATIONAL ID': DocumentType.NATIONAL_ID,
    'NATIONAL IDENTITY CARD': DocumentType.NATIONAL_ID,
    'ID CARD': DocumentType.NATIONAL_ID,
    'AADHAAR': DocumentType.AADHAAR,
    'AADHAAR CARD': DocumentType.AADHAAR,
    'AADHAR': DocumentType.AADHAAR,
    'DRIVING_LICENSE': DocumentType.DRIVING_LICENSE,
    'DRIVING LICENSE': DocumentType.DRIVING_LICENSE,
    'DRIVING LICENCE': DocumentType.DRIVING_LICENSE,
    'PERMIT': DocumentType.PERMIT,
    'TRAVEL_AUTHORIZATION': DocumentType.TRAVEL_AUTHORIZATION,
    'TRAVEL AUTHORIZATION': DocumentType.TRAVEL_AUTHORIZATION,
    'OTHER': DocumentType.OTHER,
}


class DocumentSerializer(serializers.ModelSerializer):
    """Public metadata representation of a private document (never exposes raw server path)."""

    document_type_display = serializers.CharField(source='get_document_type_display', read_only=True)
    content_url = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = (
            'id',
            'document_type',
            'document_type_display',
            'original_filename',
            'file_size',
            'mime_type',
            'document_number',
            'upload_status',
            'content_url',
            'created_at',
            'updated_at',
        )
        read_only_fields = fields

    def get_content_url(self, obj):
        return f'/api/documents/{obj.id}/content/'


class DocumentUploadSerializer(serializers.Serializer):
    """Validate and persist a private document upload."""

    document = serializers.FileField(required=False, write_only=True)
    file = serializers.FileField(required=False, write_only=True)
    document_type = serializers.CharField(required=False, default=DocumentType.PASSPORT)
    document_number = serializers.CharField(max_length=100, required=False, allow_blank=True, allow_null=True)

    def validate_document_type(self, value):
        key = str(value or '').strip().upper()
        mapped = DOCUMENT_TYPE_ALIASES.get(key)
        if not mapped:
            raise serializers.ValidationError(
                'Unsupported document type. Choose Passport, Visa, National ID, Driving License, Permit, Travel Authorization, or Other.'
            )
        return mapped

    def validate(self, attrs):
        uploaded_file = attrs.get('document') or attrs.get('file')
        detected_mime, canonical_ext, safe_filename = validate_uploaded_document(uploaded_file)
        attrs['validated_file'] = uploaded_file
        attrs['detected_mime'] = detected_mime
        attrs['canonical_ext'] = canonical_ext
        attrs['safe_filename'] = safe_filename
        return attrs

    def create(self, validated_data):
        user = self.context['request'].user
        uploaded_file = validated_data['validated_file']
        file_size = uploaded_file.size

        stored_filename, rel_path = private_document_storage.save_file(
            uploaded_file=uploaded_file,
            user_id=user.id,
            extension=validated_data['canonical_ext'],
        )

        doc_number = (validated_data.get('document_number') or '').strip() or None

        try:
            return Document.objects.create(
                user=user,
                document_type=validated_data.get('document_type', DocumentType.PASSPORT),
                original_filename=validated_data['safe_filename'],
                stored_filename=stored_filename,
                file_path=rel_path,
                file_size=file_size,
                mime_type=validated_data['detected_mime'],
                document_number=doc_number,
                upload_status=DocumentUploadStatus.VALIDATED,
            )
        except Exception:
            private_document_storage.delete_file(rel_path)
            raise
