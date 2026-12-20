"""Authenticated, ownership-enforced REST API views for Phase 5 face verification."""

from django.http import FileResponse
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.screenings.models import Screening
from common.responses import error_response, success_response

from .models import FaceVerification, FaceVerificationStatus, LivenessStatus
from .permissions import IsOwner
from .presentation import requires_override_reason
from .serializers import FaceVerificationReviewSerializer, FaceVerificationSerializer
from .services import (
    get_face_models_status,
    open_private_selfie,
    run_face_verification,
    validate_selfie_upload,
)


def _get_owned_screening(screening_id, user) -> Screening:
    try:
        screening = Screening.objects.select_related('document').get(pk=screening_id)
    except (Screening.DoesNotExist, ValueError) as exc:
        raise NotFound('Screening case not found.') from exc
    if screening.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this screening case.')
    return screening


def _get_owned_verification(verification_id, user) -> FaceVerification:
    try:
        verification = FaceVerification.objects.select_related('screening', 'document', 'reviewed_by').get(pk=verification_id)
    except (FaceVerification.DoesNotExist, ValueError) as exc:
        raise NotFound('Face verification record not found.') from exc
    if verification.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this face verification record.')
    return verification


class ScreeningFaceVerifyView(APIView):
    """Run privacy-preserving 1:1 face verification for an owned screening case."""

    permission_classes = [IsAuthenticated, IsOwner]
    parser_classes = [MultiPartParser, FormParser]

    def post(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        raw_consent = str(request.data.get('consent_given', '')).strip().lower()
        consent_given = raw_consent in {'true', '1', 'yes'}
        if not consent_given:
            return error_response(
                message='Explicit biometric consent is required before performing face verification.',
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        try:
            page_num = int(request.data.get('page', 1) or 1)
            if page_num < 1:
                raise ValueError('Page must be positive.')
        except (TypeError, ValueError):
            return error_response(
                message='Page number must be a positive integer.',
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        capture_source = str(request.data.get('capture_source') or 'upload').strip().lower()
        if capture_source not in {'camera', 'upload'}:
            capture_source = 'upload'

        try:
            selfie_bytes, selfie_ext, _ = validate_selfie_upload(request.FILES.get('selfie'))
        except ValueError as exc:
            return error_response(message=str(exc), status_code=status.HTTP_400_BAD_REQUEST)

        verification = run_face_verification(
            screening=screening,
            user=request.user,
            selfie_bytes=selfie_bytes,
            selfie_ext=selfie_ext,
            consent_given=True,
            capture_source=capture_source,
            page_num=page_num,
            request=request,
        )
        data = FaceVerificationSerializer(verification).data

        if verification.verification_status == FaceVerificationStatus.PROCESSING_FAILED:
            err_lower = (verification.error_message or '').lower()
            is_model_unavailable = (
                verification.liveness_status == LivenessStatus.LIVENESS_UNAVAILABLE
                or ('not found' in err_lower and 'model' in err_lower)
                or 'sha-256 mismatch' in err_lower
                or 'lacks cv2.' in err_lower
            )
            code = (
                status.HTTP_503_SERVICE_UNAVAILABLE
                if is_model_unavailable
                else status.HTTP_422_UNPROCESSABLE_ENTITY
            )
            return error_response(
                message=verification.error_message or 'Face verification processing failed.',
                errors={'verification': data},
                status_code=code,
            )

        return success_response(
            data={'verification': data},
            message='Face verification completed',
            status_code=status.HTTP_201_CREATED,
        )


class FaceVerificationDetailView(APIView):
    """Retrieve a single face verification record (ownership enforced; zero embeddings returned)."""

    permission_classes = [IsAuthenticated, IsOwner]

    def get(self, request, verification_id):
        verification = _get_owned_verification(verification_id, request.user)
        return success_response(
            data={'verification': FaceVerificationSerializer(verification).data},
            message='Face verification retrieved successfully',
        )


class ScreeningFaceResultsView(APIView):
    """Retrieve latest and historical face verifications for an owned screening plus model readiness."""

    permission_classes = [IsAuthenticated, IsOwner]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        qs = FaceVerification.objects.filter(screening=screening).select_related('reviewed_by').order_by('-created_at')
        latest = qs.first()
        return success_response(
            data={
                'verification': FaceVerificationSerializer(latest).data if latest else None,
                'history': FaceVerificationSerializer(qs[:15], many=True).data,
                'models': get_face_models_status(),
            },
            message='Face verification results retrieved successfully',
        )


class FaceVerificationSelfieContentView(APIView):
    """Stream short-lived private selfie image strictly to its authenticated owner."""

    permission_classes = [IsAuthenticated, IsOwner]

    def get(self, request, verification_id):
        verification = _get_owned_verification(verification_id, request.user)
        if not verification.selfie_storage_path:
            raise NotFound('Selfie artifact is not retained or has been purged.')
        try:
            fh = open_private_selfie(verification.selfie_storage_path)
        except FileNotFoundError as exc:
            raise NotFound('Stored selfie artifact could not be located.') from exc

        ext = verification.selfie_storage_path.rsplit('.', 1)[-1].lower()
        mime = 'image/png' if ext == 'png' else ('image/webp' if ext == 'webp' else 'image/jpeg')
        response = FileResponse(fh, content_type=mime)
        response['Content-Disposition'] = f'inline; filename="selfie.{ext}"'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Cache-Control'] = 'private, no-store'
        return response


class FaceVerificationReviewView(APIView):
    """Record explicit human officer review decision for a face verification."""

    permission_classes = [IsAuthenticated, IsOwner]
    parser_classes = [JSONParser]

    def post(self, request, verification_id):
        verification = _get_owned_verification(verification_id, request.user)
        serializer = FaceVerificationReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        decision = serializer.validated_data['decision']
        notes = (serializer.validated_data.get('notes') or '').strip()
        is_manual_override = requires_override_reason(verification)
        if is_manual_override and decision in {'APPROVED', 'REJECTED'} and not notes:
            return error_response(
                message=(
                    'A review reason is required when manually approving or rejecting an '
                    'uncalibrated or inconclusive biometric result.'
                ),
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        # Officer review NEVER mutates original model output (verification_status, similarity_score, etc.)
        verification.officer_review_decision = decision
        verification.officer_review_notes = notes
        verification.reviewed_by = request.user
        verification.reviewed_at = timezone.now()
        verification.save(
            update_fields=[
                'officer_review_decision',
                'officer_review_notes',
                'reviewed_by',
                'reviewed_at',
                'updated_at',
            ]
        )

        record_audit_event(
            AuditEventType.FACE_VERIFICATION_REVIEWED,
            user=request.user,
            entity_type='face_verification',
            entity_id=str(verification.id),
            request=request,
            metadata={
                'screening_id': str(verification.screening_id),
                'decision': verification.officer_review_decision,
                'manual_override': is_manual_override,
                'original_verification_status': verification.verification_status,
                'original_threshold_calibrated': verification.threshold_calibrated,
                'notes_provided': bool(notes),
            },
        )
        return success_response(
            data={'verification': FaceVerificationSerializer(verification).data},
            message='Officer review recorded successfully',
        )
