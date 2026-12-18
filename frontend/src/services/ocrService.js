import api from './api';

export async function processDocumentOcr(documentId) {
  const res = await api.post(`/ocr/documents/${encodeURIComponent(documentId)}/process/`, {}, { timeout: 60000 });
  return res?.data || res;
}

export async function fetchDocumentOcrResults(documentId) {
  const res = await api.get(`/ocr/documents/${encodeURIComponent(documentId)}/results/`);
  return res?.data || res;
}

export async function updateExtractedOcrFields(documentId, fields) {
  const res = await api.patch(`/ocr/documents/${encodeURIComponent(documentId)}/fields/`, { fields });
  return res?.data || res;
}

export async function fetchOcrJob(jobId) {
  const res = await api.get(`/ocr/jobs/${encodeURIComponent(jobId)}/`);
  return res?.data || res;
}
