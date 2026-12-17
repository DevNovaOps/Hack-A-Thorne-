import api, { USE_MOCK_DATA } from './api';
import {
  ANALYTICS_DOC_DISTRIBUTION,
  ANALYTICS_KEY_INSIGHTS,
  ANALYTICS_KPIS,
  ANALYTICS_OUTCOMES,
  ANALYTICS_TOP_ISSUES,
  ANALYTICS_TREND_SERIES,
} from '../data/mockAnalytics';
import {
  DASHBOARD_KPIS,
  DOCUMENT_TYPES_SUMMARY,
  RISK_DISTRIBUTION_DATA,
  SCREENING_ACTIVITY_BY_RANGE,
} from '../data/mockDashboard';

export async function fetchDashboardOverview(range = '7d') {
  if (USE_MOCK_DATA) {
    return {
      kpis: DASHBOARD_KPIS,
      activity: SCREENING_ACTIVITY_BY_RANGE[range] || SCREENING_ACTIVITY_BY_RANGE['7d'],
      riskDistribution: RISK_DISTRIBUTION_DATA,
      documentTypes: DOCUMENT_TYPES_SUMMARY,
      isSimulated: true,
    };
  }
  return api.get('/analytics/dashboard/', { params: { range } });
}

export async function fetchReportsAnalytics(range = '30d') {
  if (USE_MOCK_DATA) {
    return {
      kpis: ANALYTICS_KPIS,
      trends: ANALYTICS_TREND_SERIES[range] || ANALYTICS_TREND_SERIES['30d'],
      outcomes: ANALYTICS_OUTCOMES,
      docDistribution: ANALYTICS_DOC_DISTRIBUTION,
      topIssues: ANALYTICS_TOP_ISSUES,
      insights: ANALYTICS_KEY_INSIGHTS,
      isSimulated: true,
    };
  }
  return api.get('/analytics/reports/', { params: { range } });
}
