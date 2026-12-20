import axios from 'axios';
import api, { getStoredAccessToken } from './api';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api';

function parseFilenameFromHeader(disposition, fallbackFilename) {
  if (!disposition) return fallbackFilename;
  const match = /filename="?([^";\r\n]+)"?/i.exec(disposition);
  return match && match[1] ? match[1].trim() : fallbackFilename;
}

export async function fetchScreeningReport(screeningId) {
  const res = await api.get(
    `/reports/screenings/${encodeURIComponent(screeningId)}/`
  );
  return res?.data || res;
}

export async function fetchReportHistory(screeningId) {
  const res = await api.get(
    `/reports/screenings/${encodeURIComponent(screeningId)}/history/`
  );
  return res?.data || res;
}

export async function downloadBlobFromUrl(urlPath, fallbackFilename) {
  const token = getStoredAccessToken();
  const res = await axios.get(`${API_BASE_URL}${urlPath}`, {
    responseType: 'blob',
    timeout: 120000,
    withCredentials: true,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  const headers = res?.headers || {};
  const filename = parseFilenameFromHeader(headers['content-disposition'], fallbackFilename);
  const sha256 = headers['x-report-sha256'] || '';
  const version = headers['x-report-version'] || '';
  const reportId = headers['x-report-id'] || '';

  const blob = res.data instanceof Blob ? res.data : new Blob([res.data]);
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = objUrl;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(objUrl), 5000);
  return { size: blob.size, filename, sha256, version, reportId };
}

export async function downloadScreeningReportPdf(screeningId, caseNumber, version) {
  const safe = String(caseNumber || 'SCREENING').replace(/[^A-Za-z0-9_-]+/g, '_');
  const vSuffix = version ? `_v${version}` : '';
  return downloadBlobFromUrl(
    `/reports/screenings/${encodeURIComponent(screeningId)}/pdf/`,
    `VeriShield_Screening_Report_${safe}${vSuffix}.pdf`
  );
}

export async function downloadScreeningReportJson(screeningId, caseNumber, version) {
  const safe = String(caseNumber || 'SCREENING').replace(/[^A-Za-z0-9_-]+/g, '_');
  const vSuffix = version ? `_v${version}` : '';
  return downloadBlobFromUrl(
    `/reports/screenings/${encodeURIComponent(screeningId)}/export/`,
    `VeriShield_Screening_Report_${safe}${vSuffix}.json`
  );
}

export async function redownloadReportRecord(recordId, reportFormat, caseNumber, version) {
  const safe = String(caseNumber || 'SCREENING').replace(/[^A-Za-z0-9_-]+/g, '_');
  const ext = String(reportFormat || 'PDF').toLowerCase() === 'json' ? 'json' : 'pdf';
  const vSuffix = version ? `_v${version}` : '';
  return downloadBlobFromUrl(
    `/reports/${encodeURIComponent(recordId)}/download/`,
    `VeriShield_Screening_Report_${safe}${vSuffix}.${ext}`
  );
}
