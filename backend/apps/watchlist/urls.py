from django.urls import path

from .views import (
    ScreeningWatchlistCheckView,
    WatchlistDetailView,
    WatchlistListCreateView,
    WatchlistMatchReviewView,
    WatchlistStatusUpdateView,
)

urlpatterns = [
    path('', WatchlistListCreateView.as_view(), name='watchlist-list-create'),
    path('check-screening/<uuid:screening_id>/', ScreeningWatchlistCheckView.as_view(), name='watchlist-check-screening'),
    path('screenings/<uuid:screening_id>/matches/', ScreeningWatchlistCheckView.as_view(), name='watchlist-screening-matches'),
    path('matches/<uuid:match_id>/review/', WatchlistMatchReviewView.as_view(), name='watchlist-match-review'),
    path('<str:entry_id>/status/', WatchlistStatusUpdateView.as_view(), name='watchlist-status'),
    path('<str:entry_id>/', WatchlistDetailView.as_view(), name='watchlist-detail'),
]
