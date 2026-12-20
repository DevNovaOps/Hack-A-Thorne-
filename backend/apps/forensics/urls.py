from django.urls import path

from .views import (
    AIForensicAnalysisDetailView,
    AIForensicEvidenceContentView,
    DocumentAIForensicAnalyzeView,
    DocumentAIForensicResultsView,
    DocumentForensicAnalyzeView,
    DocumentForensicResultsView,
    ForensicAnalysisDetailView,
    ForensicAnalysisFindingsView,
    ForensicEvidenceContentView,
)

urlpatterns = [
    path('documents/<uuid:document_id>/analyze/', DocumentForensicAnalyzeView.as_view(), name='forensic-analyze'),
    path('documents/<uuid:document_id>/results/', DocumentForensicResultsView.as_view(), name='forensic-results'),
    path('documents/<uuid:document_id>/ai-analyze/', DocumentAIForensicAnalyzeView.as_view(), name='forensic-ai-analyze'),
    path('documents/<uuid:document_id>/ai-results/', DocumentAIForensicResultsView.as_view(), name='forensic-ai-results'),
    path('analyses/<uuid:analysis_id>/', ForensicAnalysisDetailView.as_view(), name='forensic-analysis-detail'),
    path('analyses/<uuid:analysis_id>/findings/', ForensicAnalysisFindingsView.as_view(), name='forensic-analysis-findings'),
    path(
        'analyses/<uuid:analysis_id>/evidence/<str:evidence_key>/',
        ForensicEvidenceContentView.as_view(),
        name='forensic-evidence-content',
    ),
    path('ai-analyses/<uuid:analysis_id>/', AIForensicAnalysisDetailView.as_view(), name='forensic-ai-analysis-detail'),
    path('ai-analyses/<uuid:analysis_id>/evidence/', AIForensicEvidenceContentView.as_view(), name='forensic-ai-evidence-content'),
]
