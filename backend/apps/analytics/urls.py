from django.urls import path

from .views import DashboardAnalyticsView, ReportsAnalyticsView

urlpatterns = [
    path('dashboard/', DashboardAnalyticsView.as_view(), name='analytics-dashboard'),
    path('reports/', ReportsAnalyticsView.as_view(), name='analytics-reports'),
]
