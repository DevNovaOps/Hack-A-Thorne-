import api, { USE_MOCK_DOCS_SCREENINGS } from './api';
import { SAMPLE_DOCUMENTS_GALLERY } from '../data/mockDocuments';
import { formatFileSize } from '../common/scripts/common';

export function normalizeBackendDocument(doc) {
  if (!doc) return null;
  return {
    id: doc.id,
    documentType: doc.document_type,
    documentTypeDisplay: doc.document_type_display || doc.document_type,
    fileName: doc.original_filename,
    fileSize: doc.file_size,
    sizeLabel: formatFileSize(doc.file_size || 0),
    mimeType: doc.mime_type,
    documentNumber: doc.document_number,
    uploadStatus: doc.upload_status,
    contentUrl: doc.content_url,
    createdAt: doc.created_at,
    updatedAt: doc.updated_at,
  };
}

export async function uploadDocumentFile(file, { documentType = 'Passport', documentNumber = '' } = {}) {
  if (USE_MOCK_DOCS_SCREENINGS) {
    return {
      id: `mock-doc-${Date.now()}`,
      fileName: file.name,
      fileSize: file.size,
      sizeLabel: formatFileSize(file.size),
      mimeType: file.type,
      documentType,
      documentTypeDisplay: documentType,
      uploadStatus: 'VALIDATED',
      uploadedAt: new Date().toISOString(),
      isSimulated: true,
    };
  }
  const formData = new FormData();
  formData.append('document', file);
  formData.append('document_type', documentType);
  if (documentNumber) {
    formData.append('document_number', documentNumber);
  }
  const res = await api.post('/documents/upload/', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  const doc = res?.data?.document || res?.document || res?.data || res;
  return normalizeBackendDocument(doc);
}

export async function fetchDocuments(documentType = '') {
  if (USE_MOCK_DOCS_SCREENINGS) {
    return SAMPLE_DOCUMENTS_GALLERY;
  }
  const params = documentType ? { document_type: documentType } : undefined;
  const res = await api.get('/documents/', { params });
  const list = res?.data?.documents || [];
  return list.map(normalizeBackendDocument);
}

export async function fetchDocumentById(docId) {
  const res = await api.get(`/documents/${docId}/`);
  return normalizeBackendDocument(res?.data?.document || res?.data);
}

export async function deleteDocumentById(docId) {
  return api.delete(`/documents/${docId}/`);
}

export async function fetchDocumentContentUrl(docId) {
  const blob = await api.get(`/documents/${docId}/content/`, {
    responseType: 'blob',
  });
  return URL.createObjectURL(blob);
}

export async function fetchSampleDocuments() {
  return SAMPLE_DOCUMENTS_GALLERY;
}
