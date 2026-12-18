from django.urls import path

from .views import (
    DocumentValidateView,
    DocumentValidationResultsView,
    ValidationResultDetailView,
)

urlpatterns = [
    path('documents/<uuid:document_id>/validate/', DocumentValidateView.as_view(), name='document-validate'),
    path('documents/<uuid:document_id>/results/', DocumentValidationResultsView.as_view(), name='document-validation-results'),
    path('results/<uuid:result_id>/', ValidationResultDetailView.as_view(), name='validation-result-detail'),
]
