import api from './api';

export async function fetchDashboardOverview(range = '7d') {
  const res = await api.get('/analytics/dashboard/', { params: { range } });
  return res?.data || res;
}

export async function fetchReportsAnalytics(range = '30d') {
  const res = await api.get('/analytics/reports/', { params: { range } });
  return res?.data || res;
}
