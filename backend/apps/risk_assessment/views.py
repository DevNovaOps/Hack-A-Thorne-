"""Authenticated, ownership-enforced REST API views for Phase 6 risk assessment."""

from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.parsers import JSONParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from apps.screenings.models import Screening
from common.responses import success_response

from .models import RiskAssessment
from .serializers import (
    RiskAssessmentFindingSerializer,
    RiskAssessmentReviewSerializer,
    RiskAssessmentSerializer,
    RiskAssessmentSummarySerializer,
)
from .services.risk_engine import calculate_risk_assessment


def _get_owned_screening(screening_id, user) -> Screening:
    try:
        screening = Screening.objects.select_related('document', 'user').get(pk=screening_id)
    except (Screening.DoesNotExist, ValueError) as exc:
        raise NotFound('Screening case not found.') from exc
    if screening.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this screening case.')
    return screening


def _get_owned_assessment(assessment_id, user) -> RiskAssessment:
    try:
        assessment = (
            RiskAssessment.objects.select_related('screening', 'document', 'reviewed_by')
            .prefetch_related('findings')
            .get(pk=assessment_id)
        )
    except (RiskAssessment.DoesNotExist, ValueError) as exc:
        raise NotFound('Risk assessment not found.') from exc
    if assessment.user_id != user.id:
        raise PermissionDenied('You do not have permission to access this risk assessment.')
    return assessment


class ScreeningRiskCalculateView(APIView):
    """Calculate and persist a new versioned composite RiskAssessment from real module evidence."""

    permission_classes = [IsAuthenticated]

    def post(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        assessment = calculate_risk_assessment(
            screening=screening,
            user=request.user,
            request=request,
        )
        assessment = (
            RiskAssessment.objects.select_related('screening', 'document', 'reviewed_by')
            .prefetch_related('findings')
            .get(pk=assessment.pk)
        )
        return success_response(
            data={'assessment': RiskAssessmentSerializer(assessment).data},
            message='Risk assessment calculated successfully',
            status_code=status.HTTP_201_CREATED,
        )


class ScreeningRiskLatestView(APIView):
    """Retrieve the latest risk assessment and version history for an owned screening case."""

    permission_classes = [IsAuthenticated]

    def get(self, request, screening_id):
        screening = _get_owned_screening(screening_id, request.user)
        qs = (
            RiskAssessment.objects.filter(screening=screening)
            .select_related('screening', 'document', 'reviewed_by')
            .prefetch_related('findings')
            .order_by('-version', '-created_at')
        )
        latest = qs.first()
        return success_response(
            data={
                'assessment': RiskAssessmentSerializer(latest).data if latest else None,
                'history': RiskAssessmentSummarySerializer(qs[:20], many=True).data,
            },
            message='Risk assessment retrieved successfully',
        )


class RiskAssessmentDetailView(APIView):
    """Retrieve a single persisted risk assessment record."""

    permission_classes = [IsAuthenticated]

    def get(self, request, assessment_id):
        assessment = _get_owned_assessment(assessment_id, request.user)
        return success_response(
            data={'assessment': RiskAssessmentSerializer(assessment).data},
            message='Risk assessment retrieved successfully',
        )


class RiskAssessmentBreakdownView(APIView):
    """Retrieve component breakdown and evidence coverage for an owned risk assessment."""

    permission_classes = [IsAuthenticated]

    def get(self, request, assessment_id):
        assessment = _get_owned_assessment(assessment_id, request.user)
        return success_response(
            data={
                'assessment_id': str(assessment.id),
                'version': assessment.version,
                'scoring_version': assessment.scoring_version,
                'risk_index': float(assessment.risk_index) if assessment.risk_index is not None else None,
                'risk_classification': assessment.risk_classification,
                'assessment_status': assessment.assessment_status,
                'evidence_coverage': float(assessment.evidence_coverage),
                'component_breakdown': assessment.component_breakdown,
                'evidence_summary': assessment.evidence_summary,
                'disclaimer': assessment.disclaimer,
            },
            message='Risk breakdown retrieved successfully',
        )


class RiskAssessmentFindingsView(APIView):
    """Retrieve deduplicated risk-contributing findings for an owned risk assessment."""

    permission_classes = [IsAuthenticated]

    def get(self, request, assessment_id):
        assessment = _get_owned_assessment(assessment_id, request.user)
        findings = assessment.findings.all()
        return success_response(
            data={
                'assessment_id': str(assessment.id),
                'version': assessment.version,
                'findings': RiskAssessmentFindingSerializer(findings, many=True).data,
            },
            message='Risk findings retrieved successfully',
        )


class RiskAssessmentReviewView(APIView):
    """Record explicit human officer decision without mutating risk_index or source evidence."""

    permission_classes = [IsAuthenticated]
    parser_classes = [JSONParser]

    def post(self, request, assessment_id):
        assessment = _get_owned_assessment(assessment_id, request.user)
        serializer = RiskAssessmentReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        assessment.officer_review_decision = serializer.validated_data['decision']
        assessment.officer_review_notes = serializer.validated_data['notes']
        assessment.reviewed_by = request.user
        assessment.reviewed_at = timezone.now()
        assessment.save(
            update_fields=[
                'officer_review_decision',
                'officer_review_notes',
                'reviewed_by',
                'reviewed_at',
                'updated_at',
            ]
        )

        record_audit_event(
            AuditEventType.RISK_ASSESSMENT_REVIEWED,
            user=request.user,
            entity_type='risk_assessment',
            entity_id=str(assessment.id),
            request=request,
            metadata={
                'screening_id': str(assessment.screening_id),
                'assessment_id': str(assessment.id),
                'officer_id': str(request.user.id),
                'decision': assessment.officer_review_decision,
                'original_risk_index': float(assessment.risk_index) if assessment.risk_index is not None else None,
                'scoring_version': assessment.scoring_version,
                'notes_provided': bool(assessment.officer_review_notes),
            },
        )
        return success_response(
            data={'assessment': RiskAssessmentSerializer(assessment).data},
            message='Officer risk decision recorded successfully',
        )
