from django.urls import path

from .views import (
    ScreeningReportDownloadByRecordView,
    ScreeningReportHistoryView,
    ScreeningReportJSONExportView,
    ScreeningReportPDFView,
    ScreeningReportView,
)

urlpatterns = [
    path('screenings/<uuid:screening_id>/', ScreeningReportView.as_view(), name='report-detail'),
    path('screenings/<uuid:screening_id>/pdf/', ScreeningReportPDFView.as_view(), name='report-pdf'),
    path('screenings/<uuid:screening_id>/export/', ScreeningReportJSONExportView.as_view(), name='report-export-json'),
    path('screenings/<uuid:screening_id>/history/', ScreeningReportHistoryView.as_view(), name='report-history'),
    path('<uuid:report_record_id>/download/', ScreeningReportDownloadByRecordView.as_view(), name='report-download-record'),
]
