from django.urls import path

from .views import CaseDetailView, CaseListView

urlpatterns = [
    path('', CaseListView.as_view(), name='case-list'),
    path('<str:case_id>/', CaseDetailView.as_view(), name='case-detail'),
]
