import api from './api';

export async function runDocumentValidation(documentId) {
  const res = await api.post(`/validation/documents/${encodeURIComponent(documentId)}/validate/`);
  return res?.data || res;
}

export async function fetchDocumentValidationResults(documentId) {
  const res = await api.get(`/validation/documents/${encodeURIComponent(documentId)}/results/`);
  return res?.data || res;
}
