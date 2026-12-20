import api from './api';

export async function calculateRiskAssessment(screeningId) {
  const res = await api.post(
    `/risk-assessment/screenings/${encodeURIComponent(screeningId)}/calculate/`
  );
  return res?.data || res;
}

export async function fetchLatestRiskAssessment(screeningId) {
  const res = await api.get(
    `/risk-assessment/screenings/${encodeURIComponent(screeningId)}/`
  );
  return res?.data || res;
}

export async function fetchRiskAssessmentDetail(assessmentId) {
  const res = await api.get(
    `/risk-assessment/${encodeURIComponent(assessmentId)}/`
  );
  return res?.data || res;
}

export async function fetchRiskAssessmentBreakdown(assessmentId) {
  const res = await api.get(
    `/risk-assessment/${encodeURIComponent(assessmentId)}/breakdown/`
  );
  return res?.data || res;
}

export async function fetchRiskAssessmentFindings(assessmentId) {
  const res = await api.get(
    `/risk-assessment/${encodeURIComponent(assessmentId)}/findings/`
  );
  return res?.data || res;
}

export async function submitRiskAssessmentReview(assessmentId, { decision, notes }) {
  const res = await api.post(
    `/risk-assessment/${encodeURIComponent(assessmentId)}/review/`,
    { decision, notes }
  );
  return res?.data || res;
}
