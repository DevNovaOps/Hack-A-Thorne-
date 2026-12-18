import api, { USE_MOCK_DOCS_SCREENINGS, USE_MOCK_DATA } from './api';
import { INITIAL_WORKFLOW_SUBJECTS } from '../data/mockScreenings';
import { mapBackendScreeningToCase } from './caseService';

export async function startDocumentScreening(payload) {
  if (USE_MOCK_DOCS_SCREENINGS || !payload?.documentId) {
    const preset =
      payload?.presetKey === 'rahman'
        ? INITIAL_WORKFLOW_SUBJECTS.rahman
        : INITIAL_WORKFLOW_SUBJECTS.emily;
    return { ...preset, isSimulated: true };
  }

  const body = {
    document_id: payload.documentId,
    screening_type: payload.screeningType || 'Identity & Document Screening',
    remarks: payload.remarks || '',
  };
  if (payload.caseRef && payload.caseRef.trim()) {
    body.case_number = payload.caseRef.trim();
  }

  const res = await api.post('/screenings/', body);
  const screening = res?.data?.screening || res?.data;
  return mapBackendScreeningToCase(screening);
}

export async function fetchScreenings(statusFilter = '') {
  if (USE_MOCK_DOCS_SCREENINGS) {
    return [];
  }
  const params = statusFilter ? { status: statusFilter } : undefined;
  const res = await api.get('/screenings/', { params });
  const list = res?.data?.screenings || [];
  return list.map(mapBackendScreeningToCase);
}

export async function updateScreeningStatus(screeningId, { screeningStatus, remarks }) {
  if (USE_MOCK_DOCS_SCREENINGS) {
    return { screeningId, screeningStatus, remarks, isSimulated: true };
  }
  const body = {};
  if (screeningStatus) body.screening_status = screeningStatus;
  if (remarks !== undefined) body.remarks = remarks;
  const res = await api.patch(`/screenings/${encodeURIComponent(screeningId)}/`, body);
  return mapBackendScreeningToCase(res?.data?.screening || res?.data);
}

export async function submitOfficerDecision(caseId, payload) {
  if (USE_MOCK_DATA) {
    return { caseId, ...payload, decidedAt: new Date().toISOString(), isSimulated: true };
  }
  return api.post(`/screenings/${caseId}/decision/`, payload);
}
