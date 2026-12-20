from django.urls import path

from .views import (
    DocumentContentView,
    DocumentDetailView,
    DocumentListView,
    DocumentPageImageView,
    DocumentPagesMetaView,
    DocumentUploadView,
)

urlpatterns = [
    path('upload/', DocumentUploadView.as_view(), name='document-upload'),
    path('', DocumentListView.as_view(), name='document-list'),
    path('<uuid:doc_id>/', DocumentDetailView.as_view(), name='document-detail'),
    path('<uuid:doc_id>/content/', DocumentContentView.as_view(), name='document-content'),
    path('<uuid:doc_id>/pages/', DocumentPagesMetaView.as_view(), name='document-pages-meta'),
    path('<uuid:doc_id>/pages/<int:page_num>/', DocumentPageImageView.as_view(), name='document-page-image'),
]
