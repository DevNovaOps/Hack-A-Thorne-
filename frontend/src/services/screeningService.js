import api, { USE_MOCK_DATA } from './api';
import { INITIAL_WORKFLOW_SUBJECTS } from '../data/mockScreenings';

export async function startDocumentScreening(payload) {
  if (USE_MOCK_DATA) {
    const preset = payload?.presetKey === 'rahman' ? INITIAL_WORKFLOW_SUBJECTS.rahman : INITIAL_WORKFLOW_SUBJECTS.emily;
    return { ...preset, isSimulated: true };
  }
  return api.post('/screenings/', payload);
}

export async function submitOfficerDecision(caseId, payload) {
  if (USE_MOCK_DATA) {
    return { caseId, ...payload, decidedAt: new Date().toISOString(), isSimulated: true };
  }
  return api.post(`/screenings/${caseId}/decision/`, payload);
}
