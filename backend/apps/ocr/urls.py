from django.urls import path

from .views import (
    DocumentOCRFieldsUpdateView,
    DocumentOCRProcessView,
    DocumentOCRResultsView,
    OCRJobDetailView,
    OCRJobResultsView,
)

urlpatterns = [
    path('documents/<uuid:document_id>/process/', DocumentOCRProcessView.as_view(), name='ocr-document-process'),
    path('documents/<uuid:document_id>/results/', DocumentOCRResultsView.as_view(), name='ocr-document-results'),
    path('documents/<uuid:document_id>/fields/', DocumentOCRFieldsUpdateView.as_view(), name='ocr-document-fields'),
    path('jobs/<uuid:job_id>/', OCRJobDetailView.as_view(), name='ocr-job-detail'),
    path('jobs/<uuid:job_id>/results/', OCRJobResultsView.as_view(), name='ocr-job-results'),
]
