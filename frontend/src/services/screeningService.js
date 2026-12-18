import api, { USE_MOCK_DATA } from './api';
import { INITIAL_WORKFLOW_SUBJECTS } from '../data/mockScreenings';

export async function startDocumentScreening(payload = {}) {
  if (USE_MOCK_DATA) {
    if (payload.presetKey && INITIAL_WORKFLOW_SUBJECTS[payload.presetKey]) {
      return { ...INITIAL_WORKFLOW_SUBJECTS[payload.presetKey], isSimulated: true };
    }
    return {
      caseId: payload.caseRef || `SCR-${new Date().toISOString().slice(0, 10).replace(/-/g, '')}-${Math.floor(1000 + Math.random() * 9000)}`,
      fileName: payload.fileName || 'uploaded_document',
      documentType: payload.category || 'Passport',
      screeningType: payload.screeningType || 'Identity & Document Screening',
      isSimulated: true,
    };
  }
  return api.post('/screenings/', payload);
}

export async function submitOfficerDecision(caseId, payload) {
  if (USE_MOCK_DATA) {
    return { caseId, ...payload, decidedAt: new Date().toISOString(), isSimulated: true };
  }
  return api.post(`/screenings/${caseId}/decision/`, payload);
}
