from django.urls import path

from .views import ScreeningDetailView, ScreeningListCreateView

urlpatterns = [
    path('', ScreeningListCreateView.as_view(), name='screening-list-create'),
    path('<str:screening_id>/', ScreeningDetailView.as_view(), name='screening-detail'),
]
