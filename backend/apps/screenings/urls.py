from django.urls import path

from .views import ScreeningDetailView, ScreeningListCreateView, ScreeningPersonPhotoView

urlpatterns = [
    path('', ScreeningListCreateView.as_view(), name='screening-list-create'),
    path('<str:screening_id>/photo/', ScreeningPersonPhotoView.as_view(), name='screening-person-photo'),
    path('<str:screening_id>/', ScreeningDetailView.as_view(), name='screening-detail'),
]
