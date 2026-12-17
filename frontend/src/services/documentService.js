import api, { USE_MOCK_DATA } from './api';
import { SAMPLE_DOCUMENTS_GALLERY } from '../data/mockDocuments';

export async function uploadDocumentFile(file) {
  if (USE_MOCK_DATA) {
    return {
      fileName: file.name,
      fileSize: file.size,
      mimeType: file.type,
      uploadedAt: new Date().toISOString(),
      isSimulated: true,
    };
  }
  const formData = new FormData();
  formData.append('document', file);
  return api.post('/documents/upload/', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
}

export async function fetchSampleDocuments() {
  if (USE_MOCK_DATA) {
    return SAMPLE_DOCUMENTS_GALLERY;
  }
  return api.get('/documents/samples/');
}
