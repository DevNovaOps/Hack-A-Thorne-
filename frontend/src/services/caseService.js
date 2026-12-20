import api from './api';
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

function mapRiskDisplay(classification, assessmentStatus) {
  const statusUpper = String(assessmentStatus || 'NOT_CALCULATED').toUpperCase();
  const clsUpper = String(classification || 'NOT_CALCULATED').toUpperCase();
  if (statusUpper === 'NOT_CALCULATED' || clsUpper === 'NOT_CALCULATED') {
    return 'Not Calculated';
  }
  if (clsUpper === 'INSUFFICIENT_EVIDENCE') {
    return 'Insufficient';
  }
  const map = {
    LOW: 'Low',
    MODERATE: 'Moderate',
    HIGH: 'High',
    CRITICAL: 'Critical',
  };
  return map[clsUpper] || 'Pending';
}

function mapDecisionDisplay(decision) {
  const upper = String(decision || 'PENDING').toUpperCase();
  const map = {
    PENDING: 'Pending',
    APPROVED: 'Approved',
    ESCALATED: 'Escalated',
    REJECTED: 'Rejected',
  };
  return map[upper] || upper;
}

function mapDocTypeLabel(code) {
  const upper = String(code || 'OTHER').toUpperCase();
  const map = {
    PASSPORT: 'Passport',
    VISA: 'Visa',
    NATIONAL_ID: 'National ID',
    AADHAAR: 'Aadhaar Card',
    DRIVING_LICENSE: 'Driving Licence',
    PERMIT: 'Permit',
    TRAVEL_AUTHORIZATION: 'Travel Authorization',
    OTHER: 'Other',
  };
  return map[upper] || code;
}

export function mapBackendScreeningToCase(screening) {
  if (!screening) return null;
  const doc = screening.document || {};
  const createdMs = Date.parse(screening.created_at || '') || 0;
  const rawRisk = screening.risk_index ?? screening.risk_score;
  const riskScore = rawRisk !== null && rawRisk !== undefined ? Number(rawRisk) : null;
  const riskAssessmentStatus = screening.risk_assessment_status || (riskScore === null ? 'NOT_CALCULATED' : 'CALCULATED');
  const riskClassification = screening.risk_classification || (riskScore === null ? 'NOT_CALCULATED' : 'LOW');
  const isStaleRisk = riskAssessmentStatus.startsWith('STALE_');

  const docName = doc.original_filename || 'Uploaded Document';
  const subjectName = (screening.subject_name || '').trim() || 'Pending OCR';
  const maskedDocNo = (screening.masked_document_number || '').trim() || 'Pending OCR';
  const docTypeLabel = mapDocTypeLabel(screening.effective_document_type || doc.document_type_display || doc.document_type);

  return {
    id: screening.case_number,
    backendId: screening.id,
    shortId: screening.case_number,
    documentId: doc.id || null,
    contentUrl: doc.content_url || null,
    subjectName,
    documentNumber: maskedDocNo,
    documentType: docTypeLabel,
    nationality: screening.nationality || 'Pending OCR',
    dob: screening.date_of_birth || 'Pending OCR',
    gender: screening.sex || '—',
    expiryDate: screening.expiry_date || 'Pending OCR',
    screenedAt: formatCaseTimestamp(screening.created_at),
    updatedAt: formatCaseTimestamp(screening.updated_at),
    createdTimestamp: createdMs,
    riskScore,
    riskLevel: mapRiskDisplay(riskClassification, riskAssessmentStatus),
    riskClassification,
    riskAssessmentStatus,
    isStaleRisk,
    riskVersion: screening.risk_version ?? null,
    riskScoringVersion: screening.risk_scoring_version || '',
    evidenceCoverage: Number(screening.evidence_coverage || 0),
    status: mapStatusDisplay(screening.screening_status),
    screeningStatus: screening.screening_status,
    screeningType: screening.screening_type || 'Identity & Document Screening',
    decision: mapDecisionDisplay(screening.officer_decision),
    rawDecision: screening.officer_decision || 'PENDING',
    biometricDecision: mapDecisionDisplay(screening.biometric_decision),
    watchlistMatchCount: Number(screening.watchlist_match_count || 0),
    officer: screening.officer_name || 'Officer',
    photoUrl: screening.photo_url || null,
    photoSource: screening.photo_source || 'NONE',
    selfieAvailable: Boolean(screening.selfie_available),
    portraitUrl: screening.photo_url || null,
    summary:
      screening.remarks ||
      `Document "${docName}" (${docTypeLabel}) persisted under screening ${screening.case_number}.`,
    tags: [
      `#${String(screening.effective_document_type || doc.document_type || 'document').toLowerCase()}`,
      `#${String(screening.screening_status || 'pending').toLowerCase()}`,
      ...(isStaleRisk ? ['#stale-assessment'] : []),
    ],
    findings: [],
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

export async function fetchScreeningCases(params = {}) {
  const qs = new URLSearchParams();
  if (params.q) qs.set('q', params.q);
  if (params.status && params.status !== 'All') qs.set('status', params.status);
  if (params.risk && params.risk !== 'All') qs.set('risk', params.risk);
  if (params.documentType && params.documentType !== 'All') qs.set('document_type', params.documentType);
  if (params.page) qs.set('page', String(params.page));
  if (params.pageSize) qs.set('page_size', String(params.pageSize));
  const suffix = qs.toString() ? `?${qs.toString()}` : '';
  const res = await api.get(`/cases/${suffix}`);
  const list = res?.data?.cases || [];
  return list.map(mapBackendScreeningToCase);
}

export async function fetchCaseById(caseId) {
  const res = await api.get(`/cases/${encodeURIComponent(caseId)}/`);
  const item = res?.data?.case || res?.data;
  return mapBackendScreeningToCase(item);
}

export async function fetchCaseDetailsBundle(caseId) {
  const res = await api.get(`/cases/${encodeURIComponent(caseId)}/`);
  const data = res?.data || {};
  return {
    caseItem: mapBackendScreeningToCase(data.case),
    details: data.details || null,
    watchlistMatches: Array.isArray(data.watchlist_matches) ? data.watchlist_matches : [],
  };
}
