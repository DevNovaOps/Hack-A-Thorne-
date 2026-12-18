import api from './api';
import { mapBackendScreeningToCase } from './caseService';

export async function startDocumentScreening(payload) {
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
  const params = statusFilter ? { status: statusFilter } : undefined;
  const res = await api.get('/screenings/', { params });
  const list = res?.data?.screenings || [];
  return list.map(mapBackendScreeningToCase);
}

export async function updateScreeningStatus(screeningId, { screeningStatus, remarks }) {
  const body = {};
  if (screeningStatus) body.screening_status = screeningStatus;
  if (remarks !== undefined) body.remarks = remarks;
  const res = await api.patch(`/screenings/${encodeURIComponent(screeningId)}/`, body);
  return mapBackendScreeningToCase(res?.data?.screening || res?.data);
}

export async function submitOfficerDecision(caseId, payload) {
  return api.post(`/screenings/${encodeURIComponent(caseId)}/decision/`, payload);
}
