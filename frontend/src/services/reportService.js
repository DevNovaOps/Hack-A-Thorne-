import api from './api';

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
  const res = await api.get(urlPath, { responseType: 'blob', timeout: 120000 });
  const blob = res instanceof Blob ? res : new Blob([res]);
  const objUrl = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = objUrl;
  a.download = fallbackFilename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(objUrl), 5000);
  return blob.size;
}

export async function downloadScreeningReportPdf(screeningId, caseNumber) {
  const safe = String(caseNumber || 'SCREENING').replace(/[^A-Za-z0-9_-]+/g, '_');
  return downloadBlobFromUrl(
    `/reports/screenings/${encodeURIComponent(screeningId)}/pdf/`,
    `VeriShield_Screening_Report_${safe}.pdf`
  );
}

export async function downloadScreeningReportJson(screeningId, caseNumber) {
  const safe = String(caseNumber || 'SCREENING').replace(/[^A-Za-z0-9_-]+/g, '_');
  return downloadBlobFromUrl(
    `/reports/screenings/${encodeURIComponent(screeningId)}/export/`,
    `VeriShield_Screening_Report_${safe}.json`
  );
}

export async function redownloadReportRecord(recordId, reportFormat, caseNumber) {
  const safe = String(caseNumber || 'SCREENING').replace(/[^A-Za-z0-9_-]+/g, '_');
  const ext = String(reportFormat || 'PDF').toLowerCase() === 'json' ? 'json' : 'pdf';
  return downloadBlobFromUrl(
    `/reports/${encodeURIComponent(recordId)}/download/`,
    `VeriShield_Screening_Report_${safe}.${ext}`
  );
}
