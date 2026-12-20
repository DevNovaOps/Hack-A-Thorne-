from django.contrib import admin

from .models import WatchlistEntry, WatchlistMatch


@admin.register(WatchlistEntry)
class WatchlistEntryAdmin(admin.ModelAdmin):
    list_display = ('watchlist_id', 'subject_name', 'document_number_masked', 'severity', 'status', 'created_at')
    list_filter = ('severity', 'status')
    search_fields = ('watchlist_id', 'subject_name', 'document_number_masked', 'reason')


@admin.register(WatchlistMatch)
class WatchlistMatchAdmin(admin.ModelAdmin):
    list_display = ('screening', 'watchlist_entry', 'match_type', 'similarity_score', 'review_status', 'created_at')
    list_filter = ('match_type', 'review_status')
