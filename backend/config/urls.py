"""Root URL configuration for VeriShield AI backend."""

from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/core/', include('apps.core.urls')),
    path('api/auth/', include('apps.accounts.urls')),
    path('api/audit/', include('apps.audit.urls')),
    path('api/documents/', include('apps.documents.urls')),
    path('api/screenings/', include('apps.screenings.urls')),
    path('api/cases/', include('apps.screenings.case_urls')),
    path('api/ocr/', include('apps.ocr.urls')),
    path('api/validation/', include('apps.validation.urls')),
    path('api/forensics/', include('apps.forensics.urls')),
    path('api/face-verification/', include('apps.face_verification.urls')),
    path('api/risk-assessment/', include('apps.risk_assessment.urls')),
    path('api/reports/', include('apps.reports.urls')),
    path('api/watchlist/', include('apps.watchlist.urls')),
    path('api/analytics/', include('apps.analytics.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
