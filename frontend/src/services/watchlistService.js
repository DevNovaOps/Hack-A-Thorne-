import api from './api';

export async function fetchWatchlistEntries({ q = '', severity = 'ALL', status = 'ALL', page = 1, pageSize = 20 } = {}) {
  const params = new URLSearchParams();
  if (q.trim()) params.set('q', q.trim());
  if (severity && severity !== 'ALL') params.set('severity', severity);
  if (status && status !== 'ALL') params.set('status', status);
  params.set('page', String(page));
  params.set('page_size', String(pageSize));
  const res = await api.get(`/watchlist/?${params.toString()}`);
  return res?.data || { entries: [], pagination: { page: 1, page_size: pageSize, total: 0, total_pages: 1 } };
}

export async function createWatchlistEntry(payload) {
  const res = await api.post('/watchlist/', payload);
  return res?.data?.entry || res?.entry;
}

export async function updateWatchlistEntry(entryId, payload) {
  const res = await api.patch(`/watchlist/${encodeURIComponent(entryId)}/`, payload);
  return res?.data?.entry || res?.entry;
}

export async function updateWatchlistEntryStatus(entryId, status) {
  const res = await api.post(`/watchlist/${encodeURIComponent(entryId)}/status/`, { status });
  return res?.data?.entry || res?.entry;
}

export async function runWatchlistCheckForScreening(screeningId) {
  const res = await api.post(`/watchlist/check-screening/${encodeURIComponent(screeningId)}/`);
  return res?.data || { matches: [], checked_match_count: 0 };
}

export async function fetchWatchlistMatchesForScreening(screeningId) {
  const res = await api.get(`/watchlist/screenings/${encodeURIComponent(screeningId)}/matches/`);
  return res?.data?.matches || [];
}

export async function reviewWatchlistMatch(matchId, { review_status, notes }) {
  const res = await api.post(`/watchlist/matches/${encodeURIComponent(matchId)}/review/`, {
    review_status,
    notes,
  });
  return res?.data?.match || res?.match;
}
