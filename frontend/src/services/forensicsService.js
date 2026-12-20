import api from './api';

export async function runForensicAnalysis(documentId, { page = 1 } = {}) {
  const res = await api.post(`/forensics/documents/${encodeURIComponent(documentId)}/analyze/`, { page });
  return res?.data || res;
}

export async function fetchDocumentForensicResults(documentId, { page } = {}) {
  const params = page ? { page } : undefined;
  const res = await api.get(`/forensics/documents/${encodeURIComponent(documentId)}/results/`, { params });
  return res?.data || res;
}

export async function fetchForensicEvidenceBlobUrl(analysisId, evidenceKey) {
  const blob = await api.get(
    `/forensics/analyses/${encodeURIComponent(analysisId)}/evidence/${encodeURIComponent(evidenceKey)}/`,
    { responseType: 'blob' }
  );
  return URL.createObjectURL(blob);
}
