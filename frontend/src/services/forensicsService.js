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

export async function runAIForensicAnalysis(
  documentId,
  { page = 1, pages, runAll = false, model = 'trufor' } = {}
) {
  const payload = { page, model };
  if (runAll) {
    payload.run_all = true;
  } else if (Array.isArray(pages) && pages.length > 0) {
    payload.pages = pages;
  }
  const isBatch = Boolean(runAll || (Array.isArray(pages) && pages.length > 1));
  const res = await api.post(
    `/forensics/documents/${encodeURIComponent(documentId)}/ai-analyze/`,
    payload,
    { timeout: isBatch ? 300000 : 180000 }
  );
  return res?.data || res;
}

export async function fetchDocumentAIForensicResults(documentId, { page, model } = {}) {
  const params = {};
  if (page) params.page = page;
  if (model) params.model = model;
  const res = await api.get(
    `/forensics/documents/${encodeURIComponent(documentId)}/ai-results/`,
    { params }
  );
  return res?.data || res;
}

export async function fetchAIEvidenceBlobUrl(analysisId, kind = 'localization') {
  const blob = await api.get(
    `/forensics/ai-analyses/${encodeURIComponent(analysisId)}/evidence/`,
    { params: { kind }, responseType: 'blob' }
  );
  return URL.createObjectURL(blob);
}
