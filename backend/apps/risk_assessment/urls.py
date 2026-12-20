from django.urls import path

from .views import (
    RiskAssessmentBreakdownView,
    RiskAssessmentDetailView,
    RiskAssessmentFindingsView,
    RiskAssessmentReviewView,
    ScreeningRiskCalculateView,
    ScreeningRiskLatestView,
)

urlpatterns = [
    path('screenings/<uuid:screening_id>/calculate/', ScreeningRiskCalculateView.as_view(), name='risk-calculate'),
    path('screenings/<uuid:screening_id>/', ScreeningRiskLatestView.as_view(), name='risk-latest'),
    path('<uuid:assessment_id>/', RiskAssessmentDetailView.as_view(), name='risk-detail'),
    path('<uuid:assessment_id>/breakdown/', RiskAssessmentBreakdownView.as_view(), name='risk-breakdown'),
    path('<uuid:assessment_id>/findings/', RiskAssessmentFindingsView.as_view(), name='risk-findings'),
    path('<uuid:assessment_id>/review/', RiskAssessmentReviewView.as_view(), name='risk-review'),
]
