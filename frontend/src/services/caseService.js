import api, { USE_MOCK_DOCS_SCREENINGS } from './api';
import { INITIAL_CASES } from '../data/mockCases';
import { formatFileSize } from '../common/scripts/common';

function formatCaseTimestamp(isoString) {
  if (!isoString) return '—';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function mapStatusDisplay(status) {
  const upper = String(status || 'PENDING').toUpperCase();
  const labels = {
    PENDING: 'Pending',
    QUEUED: 'Queued',
    PROCESSING: 'Processing',
    COMPLETED: 'Completed',
    FAILED: 'Failed',
  };
  return labels[upper] || upper;
}

export function mapBackendScreeningToCase(screening) {
  if (!screening) return null;
  const doc = screening.document || {};
  const createdMs = Date.parse(screening.created_at || '') || Date.now();
  const rawRisk = screening.risk_score;
  const riskScore = rawRisk !== null && rawRisk !== undefined ? Number(rawRisk) : null;
  const riskLevel =
    riskScore === null
      ? 'Pending'
      : riskScore >= 70
        ? 'High'
        : riskScore >= 35
          ? 'Medium'
          : 'Low';

  const docName = doc.original_filename || 'Uploaded Document';
  const subjectName = docName.replace(/\.[^/.]+$/, '').replace(/[_-]+/g, ' ').toUpperCase();

  return {
    id: screening.case_number,
    backendId: screening.id,
    shortId: screening.case_number,
    documentId: doc.id || null,
    contentUrl: doc.content_url || null,
    subjectName: subjectName || 'DOCUMENT HOLDER',
    documentNumber: doc.document_number || 'Pending OCR',
    documentType: doc.document_type_display || doc.document_type || 'Passport',
    nationality: 'Pending Verification',
    dob: 'Pending OCR',
    gender: '—',
    expiryDate: 'Pending OCR',
    screenedAt: formatCaseTimestamp(screening.created_at),
    updatedAt: formatCaseTimestamp(screening.updated_at),
    createdTimestamp: createdMs,
    riskScore,
    riskLevel,
    status: mapStatusDisplay(screening.screening_status),
    screeningStatus: screening.screening_status,
    screeningType: screening.screening_type || 'Identity & Document Screening',
    decision: 'Pending',
    officer: screening.officer_name || 'Officer',
    portraitUrl: '/assets/images/emily-carter.jpg',
    summary:
      screening.remarks ||
      `Document "${docName}" staged for ${screening.screening_type || 'Identity & Document Screening'}. AI screening modules pending in Phase 3+.`,
    tags: [
      `#${String(doc.document_type || 'document').toLowerCase()}`,
      `#${String(screening.screening_status || 'pending').toLowerCase()}`,
    ],
    findings: [
      {
        title: 'Private Document Validated',
        module: 'Intake',
        detail: `${docName} (${formatFileSize(doc.file_size || 0)}, ${doc.mime_type || 'file'}) stored securely.`,
        severity: 'Low',
      },
    ],
    timeline: [
      {
        time: formatCaseTimestamp(screening.created_at),
        event: `Screening case ${screening.case_number} created by ${screening.officer_name || 'Officer'}`,
      },
    ],
    notes: screening.remarks
      ? [
          {
            id: `note-${screening.id}`,
            author: screening.officer_name || 'Officer',
            time: formatCaseTimestamp(screening.created_at),
            text: screening.remarks,
          },
        ]
      : [],
    evidence: doc.id
      ? [
          {
            id: doc.id,
            name: docName,
            kind: 'Documents',
            size: formatFileSize(doc.file_size || 0),
            contentUrl: doc.content_url,
          },
        ]
      : [],
  };
}

export async function fetchScreeningCases() {
  if (USE_MOCK_DOCS_SCREENINGS) {
    return INITIAL_CASES;
  }
  const res = await api.get('/cases/');
  const list = res?.data?.cases || [];
  return list.map(mapBackendScreeningToCase);
}

export async function fetchCaseById(caseId) {
  if (USE_MOCK_DOCS_SCREENINGS) {
    return INITIAL_CASES.find((c) => c.id === caseId || c.shortId === caseId) || INITIAL_CASES[0];
  }
  try {
    const res = await api.get(`/cases/${encodeURIComponent(caseId)}/`);
    const item = res?.data?.case || res?.data;
    return mapBackendScreeningToCase(item);
  } catch (err) {
    const demoMatch = INITIAL_CASES.find((c) => c.id === caseId || c.shortId === caseId);
    if (demoMatch) return demoMatch;
    throw err;
  }
}
