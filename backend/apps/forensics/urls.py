from django.urls import path

from .views import (
    DocumentForensicAnalyzeView,
    DocumentForensicResultsView,
    ForensicAnalysisDetailView,
    ForensicAnalysisFindingsView,
    ForensicEvidenceContentView,
)

urlpatterns = [
    path('documents/<uuid:document_id>/analyze/', DocumentForensicAnalyzeView.as_view(), name='forensic-analyze'),
    path('documents/<uuid:document_id>/results/', DocumentForensicResultsView.as_view(), name='forensic-results'),
    path('analyses/<uuid:analysis_id>/', ForensicAnalysisDetailView.as_view(), name='forensic-analysis-detail'),
    path('analyses/<uuid:analysis_id>/findings/', ForensicAnalysisFindingsView.as_view(), name='forensic-analysis-findings'),
    path(
        'analyses/<uuid:analysis_id>/evidence/<str:evidence_key>/',
        ForensicEvidenceContentView.as_view(),
        name='forensic-evidence-content',
    ),
]
