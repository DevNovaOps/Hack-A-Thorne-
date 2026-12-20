from django.urls import path

from .views import (
    FaceVerificationDetailView,
    FaceVerificationReviewView,
    FaceVerificationSelfieContentView,
    ScreeningFaceResultsView,
    ScreeningFaceVerifyView,
)

urlpatterns = [
    path('screenings/<uuid:screening_id>/verify/', ScreeningFaceVerifyView.as_view(), name='face-verify'),
    path('screenings/<uuid:screening_id>/results/', ScreeningFaceResultsView.as_view(), name='face-results'),
    path('<uuid:verification_id>/', FaceVerificationDetailView.as_view(), name='face-detail'),
    path('<uuid:verification_id>/selfie/', FaceVerificationSelfieContentView.as_view(), name='face-selfie'),
    path('<uuid:verification_id>/review/', FaceVerificationReviewView.as_view(), name='face-review'),
]
