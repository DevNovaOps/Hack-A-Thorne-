import api, { USE_MOCK_DATA } from './api';
import { INITIAL_CASES } from '../data/mockCases';

export async function fetchScreeningCases() {
  if (USE_MOCK_DATA) {
    return INITIAL_CASES;
  }
  return api.get('/cases/');
}

export async function fetchCaseById(caseId) {
  if (USE_MOCK_DATA) {
    return INITIAL_CASES.find((c) => c.id === caseId || c.shortId === caseId) || INITIAL_CASES[0];
  }
  return api.get(`/cases/${caseId}/`);
}
