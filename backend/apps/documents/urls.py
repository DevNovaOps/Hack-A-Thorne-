from django.urls import path

from .views import (
    DocumentContentView,
    DocumentDetailView,
    DocumentListView,
    DocumentUploadView,
)

urlpatterns = [
    path('upload/', DocumentUploadView.as_view(), name='document-upload'),
    path('', DocumentListView.as_view(), name='document-list'),
    path('<uuid:doc_id>/', DocumentDetailView.as_view(), name='document-detail'),
    path('<uuid:doc_id>/content/', DocumentContentView.as_view(), name='document-content'),
]
