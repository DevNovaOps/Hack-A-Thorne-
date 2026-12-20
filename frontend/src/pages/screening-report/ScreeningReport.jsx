import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Download,
  ExternalLink,
  FileJson,
  FileText,
  History,
  MinusCircle,
  Printer,
  RefreshCw,
  ShieldAlert,
  XCircle,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import PrivatePersonPhoto from '../../common/components/PrivatePersonPhoto/PrivatePersonPhoto';
import { useScreening } from '../../hooks/useScreening';
import {
  downloadScreeningReportJson,
  downloadScreeningReportPdf,
  fetchScreeningReport,
  redownloadReportRecord,
} from '../../services/reportService';
import './ScreeningReport.css';

function formatErr(err, fallback) {
  const status = err?.response?.status;
  const msg = err?.response?.data?.message || err?.message;
  if (status === 401) return 'Authentication required (401). Please sign in again.';
  if (status === 403) return 'Access denied (403) for this screening report.';
  if (status === 404) return msg || 'Screening report not found (404).';
  return msg || fallback;
}

function toneForStatus(status) {
  const s = String(status || '').toUpperCase();
  if (['COMPLETED', 'PASS', 'LOW', 'APPROVED', 'NO_ANOMALY_DETECTED', 'GOOD'].includes(s)) return 'success';
  if (['FAILED', 'FAIL', 'HIGH', 'CRITICAL', 'REJECTED', 'POTENTIAL_ANOMALY'].includes(s)) return 'danger';
  if (['NOT_STARTED', 'NOT_APPLICABLE', 'INSUFFICIENT_EVIDENCE', 'UNUSABLE'].includes(s)) return 'neutral';
  return 'warning';
}

function StatusIcon({ tone }) {
  if (tone === 'success') return <CheckCircle2 size={13} aria-hidden="true" />;
  if (tone === 'danger') return <XCircle size={13} aria-hidden="true" />;
  if (tone === 'neutral') return <MinusCircle size={13} aria-hidden="true" />;
  return <AlertTriangle size={13} aria-hidden="true" />;
}

export default function ScreeningReport() {
  const navigate = useNavigate();
  const { workflowData, uploadedFile, cases } = useScreening();

  const screeningId = useMemo(() => {
    if (uploadedFile?.screeningId) return uploadedFile.screeningId;
    if (workflowData.caseId) {
      const match = (cases || []).find(
        (c) => c.id === workflowData.caseId || c.backendId === workflowData.caseId
      );
      if (match?.backendId) return match.backendId;
    }
    return null;
  }, [uploadedFile?.screeningId, workflowData.caseId, cases]);

  const [report, setReport] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [noticeMsg, setNoticeMsg] = useState('');
  const [pdfBusy, setPdfBusy] = useState(false);
  const [jsonBusy, setJsonBusy] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);

  const loadReport = useCallback(async () => {
    if (!screeningId) return;
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await fetchScreeningReport(screeningId);
      setReport(data?.report || null);
      setHistory(Array.isArray(data?.history) ? data.history : []);
    } catch (err) {
      setErrorMsg(formatErr(err, 'Unable to load screening report.'));
    } finally {
      setLoading(false);
    }
  }, [screeningId]);

  useEffect(() => {
    loadReport();
  }, [loadReport]);

  const handleDownloadPdf = async () => {
    if (!screeningId) return;
    setPdfBusy(true);
    setErrorMsg('');
    setNoticeMsg('');
    try {
      const result = await downloadScreeningReportPdf(screeningId, report?.metadata?.case_number);
      const hashNote = result.sha256 ? ` · SHA-256: ${result.sha256.slice(0, 14)}…` : '';
      setNoticeMsg(`Downloaded ${result.filename} (${(result.size / 1024).toFixed(1)} KB)${hashNote}`);
      loadReport();
    } catch (err) {
      setErrorMsg(formatErr(err, 'Failed to generate PDF report.'));
    } finally {
      setPdfBusy(false);
    }
  };

  const handleDownloadJson = async () => {
    if (!screeningId) return;
    setJsonBusy(true);
    setErrorMsg('');
    setNoticeMsg('');
    try {
      const result = await downloadScreeningReportJson(screeningId, report?.metadata?.case_number);
      const hashNote = result.sha256 ? ` · SHA-256: ${result.sha256.slice(0, 14)}…` : '';
      setNoticeMsg(`Exported ${result.filename} (${(result.size / 1024).toFixed(1)} KB)${hashNote}`);
      loadReport();
    } catch (err) {
      setErrorMsg(formatErr(err, 'Failed to export JSON report.'));
    } finally {
      setJsonBusy(false);
    }
  };

  const handleRedownload = async (rec) => {
    try {
      setErrorMsg('');
      const result = await redownloadReportRecord(rec.id, rec.report_format, report?.metadata?.case_number, rec.version);
      setNoticeMsg(`Re-downloaded ${result.filename || rec.filename || rec.report_id} (${rec.report_format}).`);
    } catch (err) {
      setErrorMsg(formatErr(err, 'Unable to re-download report record.'));
    }
  };

  const meta = report?.metadata || {};
  const exec = report?.executive_summary || {};
  const subj = report?.subject_document || {};
  const pipeline = report?.pipeline || [];
  const ocr = report?.ocr || {};
  const val = report?.validation || {};
  const forensics = report?.forensics || {};
  const bio = report?.biometrics || {};
  const risk = report?.risk_assessment || {};
  const decision = report?.officer_decision || {};
  const auditTrail = report?.audit_trail || [];
  const limitations = report?.limitations || [];
  const sev = exec.severity_breakdown || {};
  const riskTone = toneForStatus(exec.risk_classification);

  if (!screeningId) {
    return (
      <DashboardLayout
        title="Screening"
        accentTitle="Report"
        subtitle="Comprehensive enterprise screening report from persisted evidence."
        breadcrumbs={[
          { label: 'Workspace', path: '/dashboard' },
          { label: 'Screening', path: '/screening/new' },
          { label: 'Report' },
        ]}
        bannerIcon={ClipboardCheck}
      >
        <ScreeningStepper currentStep={8} />
        <section className="vs-card vs-rep__empty">
          <h2>No Screening Case Staged</h2>
          <p>Upload a document and run screening modules before viewing the full report.</p>
          <Button variant="primary" onClick={() => navigate('/screening/new')}>
            <span>Go to New Screening</span>
          </Button>
        </section>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout
      title="Screening"
      accentTitle="Report"
      subtitle="Enterprise immigration-security report assembled strictly from persisted Phase 1–7 records."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Report' },
      ]}
      bannerIcon={ClipboardCheck}
      headerActions={
        <div className="vs-rep__actions no-print">
          <Button variant="secondary" size="sm" onClick={() => setHistoryOpen(true)} disabled={history.length === 0}>
            <History size={14} aria-hidden="true" />
            <span>History ({history.length})</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={loadReport} disabled={loading}>
            <RefreshCw size={14} aria-hidden="true" />
            <span>Refresh</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={handleDownloadJson} disabled={jsonBusy || !report}>
            <FileJson size={14} aria-hidden="true" />
            <span>{jsonBusy ? 'Exporting...' : 'Export JSON'}</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={() => window.print()} disabled={!report}>
            <Printer size={14} aria-hidden="true" />
            <span>Print</span>
          </Button>
          <Button variant="primary" size="sm" onClick={handleDownloadPdf} disabled={pdfBusy || !report}>
            <Download size={14} aria-hidden="true" />
            <span>{pdfBusy ? 'Generating PDF...' : 'Download PDF'}</span>
          </Button>
        </div>
      }
    >
      <div className="no-print">
        <ScreeningStepper currentStep={8} />
      </div>

      {errorMsg && (
        <div className="vs-status-banner is-error no-print" role="alert" style={{ marginBottom: '16px' }}>
          <AlertTriangle size={18} aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}
      {noticeMsg && (
        <div className="vs-status-banner is-success no-print" role="status" style={{ marginBottom: '16px' }}>
          <CheckCircle2 size={18} aria-hidden="true" />
          <span>{noticeMsg}</span>
        </div>
      )}
      {report && meta.is_stale && (
        <div className="vs-status-banner is-warning no-print" role="alert" style={{ marginBottom: '16px' }}>
          <AlertTriangle size={18} aria-hidden="true" />
          <span>
            <strong>Outdated / Stale Report:</strong>{' '}
            {(meta.stale_reasons || []).join(' ')}
          </span>
        </div>
      )}

      {loading && !report ? (
        <section className="vs-card vs-rep__empty">
          <p>Loading persisted screening report...</p>
        </section>
      ) : report ? (
        <div className="vs-rep__doc">
          {/* 1. Report Header */}
          <section className="vs-card vs-card--glow-blue vs-rep__header-card">
            <div className="vs-rep__header-top">
              <div>
                <span className="vs-rep__eyebrow">VERISHIELD AI · SCREENING REPORT</span>
                <h2>{meta.case_number || 'Screening Case'}</h2>
                <small className="vs-rep__muted">
                  Report ID: <strong>{meta.report_id}</strong> · v{meta.report_version} · {meta.confidentiality}
                </small>
              </div>
              <span className={`vs-rep__pill is-${toneForStatus(meta.screening_assessment_status || meta.overall_status)}`}>
                <StatusIcon tone={toneForStatus(meta.screening_assessment_status || meta.overall_status)} />
                <span>{String(meta.screening_assessment_status || meta.overall_status || '').replaceAll('_', ' ')}</span>
              </span>
            </div>
            <div className="vs-rep__meta-grid">
              <div><span>Report Status</span><strong>{String(meta.report_generation_status || 'GENERATED').replaceAll('_', ' ')}</strong></div>
              <div><span>Assessment Status</span><strong>{String(meta.screening_assessment_status || meta.overall_status || '').replaceAll('_', ' ')}</strong></div>
              <div><span>Risk Calculation</span><strong>{String(meta.risk_calculation_status || '—').replaceAll('_', ' ')}</strong></div>
              <div><span>Officer Decision</span><strong>{String(meta.officer_decision_status || decision.decision || 'PENDING').replaceAll('_', ' ')}</strong></div>
              <div><span>Screening ID</span><strong>{meta.screening_id}</strong></div>
              <div><span>Document Type</span><strong>{meta.document_type}</strong></div>
              <div>
                <span>Generated</span>
                <strong><Clock size={12} aria-hidden="true" /> {new Date(meta.generated_at).toLocaleString()}</strong>
              </div>
              <div><span>Schema / Filename</span><strong>{meta.schema_version} · {meta.pdf_filename}</strong></div>
            </div>
            {meta.content_sha256 && (
              <p className="vs-rep__disclaimer" style={{ marginTop: '10px' }}>
                <strong>Payload SHA-256:</strong> <code>{meta.content_sha256}</code> — verifies generated report snapshot integrity only (not document authenticity).
              </p>
            )}
          </section>

          {/* 2. Executive Summary */}
          <section className="vs-card vs-rep__section">
            <h3>1. Executive Summary</h3>
            <div className="vs-rep__exec-grid">
              <div className={`vs-rep__hero-score is-${riskTone}`}>
                <span>Composite Risk Index</span>
                <strong>
                  {exec.risk_index !== null && exec.risk_index !== undefined
                    ? `${Number(exec.risk_index).toFixed(1)}`
                    : 'N/A'}
                  {exec.risk_index !== null && exec.risk_index !== undefined && <small>/100</small>}
                </strong>
                <span className={`vs-rep__pill is-${riskTone}`}>
                  {String(exec.numerical_risk_category || exec.risk_classification || '').replaceAll('_', ' ')}
                </span>
              </div>
              <div className="vs-rep__exec-body">
                <div className="vs-rep__kv-grid" style={{ gridTemplateColumns: '1fr', gap: '6px', marginBottom: '8px' }}>
                  <div>
                    <span>1. Numerical Risk Category</span>
                    <strong>{String(exec.numerical_risk_category || exec.risk_classification || '').replaceAll('_', ' ')}</strong>
                  </div>
                  <div>
                    <span>2. Mandatory Review Triggers</span>
                    <strong>
                      {(exec.mandatory_review_triggers || exec.recommendation_triggers || []).length > 0
                        ? (exec.mandatory_review_triggers || exec.recommendation_triggers).join(' • ')
                        : 'None triggered'}
                    </strong>
                  </div>
                </div>
                <div className="vs-rep__rec-row">
                  <ShieldAlert size={18} aria-hidden="true" />
                  <strong>3. {exec.final_recommendation || exec.recommendation}</strong>
                </div>
                <p>{exec.recommendation_explanation}</p>
                <div className="vs-rep__sev-strip">
                  <span>Critical: <strong>{sev.CRITICAL || 0}</strong></span>
                  <span>High: <strong>{sev.HIGH || 0}</strong></span>
                  <span>Medium: <strong>{sev.MEDIUM || 0}</strong></span>
                  <span>Low: <strong>{sev.LOW || 0}</strong></span>
                  <span>Coverage: <strong>{Number(exec.evidence_coverage || 0).toFixed(1)}%</strong></span>
                  <span>Completeness: <strong>{String(exec.assessment_status || '').replaceAll('_', ' ')}</strong></span>
                </div>
                {(exec.coverage_why_partial || []).length > 0 && (
                  <p className="vs-rep__muted" style={{ marginTop: '6px' }}>
                    <strong>Why coverage is below 100%:</strong> {exec.coverage_why_partial.join(' | ')}
                  </p>
                )}
              </div>
            </div>
            <p className="vs-rep__narrative">{exec.narrative}</p>
          </section>

          {/* 3. Subject & Document Information */}
          <section className="vs-card vs-rep__section">
            <h3>2. Subject &amp; Document Information (Sensitive Values Masked)</h3>
            <div style={{ display: 'flex', gap: '18px', alignItems: 'center', flexWrap: 'wrap' }}>
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '4px' }}>
                <PrivatePersonPhoto
                  photoUrl={subj.photo_url}
                  source={subj.photo_source}
                  alt={subj.document_type || 'Screened subject'}
                  size={84}
                  rounded="square"
                  thumb={false}
                />
                <small className="vs-rep__muted" style={{ fontSize: '0.68rem' }}>
                  {subj.photo_source === 'SELFIE' ? 'Submitted Selfie' : 'No selfie stored'}
                </small>
              </div>
              <div className="vs-rep__kv-grid" style={{ flex: 1, minWidth: '240px' }}>
                <div><span>Document Type</span><strong>{subj.document_type}</strong></div>
                <div><span>Masked Document Number</span><strong>{subj.masked_document_number}</strong></div>
                <div><span>Issuing Country</span><strong>{subj.issuing_country}</strong></div>
                <div><span>Expiry Date</span><strong>{subj.expiry_date}</strong></div>
                <div><span>Classification</span><strong>{subj.classification_status}</strong></div>
                <div><span>OCR Status</span><strong>{subj.ocr_status}</strong></div>
                <div><span>Watchlist Cross-Check</span><strong>{(report.watchlist_matches || []).length > 0 ? `${report.watchlist_matches.length} potential match(es)` : 'No matches recorded'}</strong></div>
              </div>
            </div>
          </section>

          {/* 4. All 8 Screening Pipeline Stages */}
          <section className="vs-card vs-rep__section">
            <h3>3. Screening Pipeline (8 Stages — Persisted Statuses)</h3>
            <div className="vs-table-wrap">
              <table className="vs-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Stage</th>
                    <th>Status</th>
                    <th>Actual Measured Output</th>
                    <th>Flags</th>
                    <th className="no-print">Source</th>
                  </tr>
                </thead>
                <tbody>
                  {pipeline.map((st) => {
                    const t = toneForStatus(st.status);
                    return (
                      <tr key={st.key}>
                        <td>{st.stage}</td>
                        <td><strong>{st.label}</strong></td>
                        <td>
                          <span className={`vs-rep__pill is-${t}`}>
                            <StatusIcon tone={t} />
                            <span>{String(st.status || '').replaceAll('_', ' ')}</span>
                          </span>
                        </td>
                        <td>{st.output}</td>
                        <td>{st.findings_count}</td>
                        <td className="no-print">
                          <button type="button" className="vs-rep__link" onClick={() => navigate(st.route)}>
                            Open <ExternalLink size={11} aria-hidden="true" />
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          {/* 5. OCR & Identity Extraction */}
          <section className="vs-card vs-rep__section">
            <div className="vs-rep__sec-head">
              <h3>4. OCR &amp; Identity Extraction</h3>
              <span className={`vs-rep__pill is-${toneForStatus(ocr.status)}`}>{String(ocr.status || '').replaceAll('_', ' ')}</span>
            </div>
            {!ocr.available ? (
              <p className="vs-rep__muted">OCR extraction has not produced persisted results for this case.</p>
            ) : (
              <>
                <p className="vs-rep__muted">
                  Engine: <strong>{ocr.engine_name}</strong> · Language: <strong>{ocr.detected_language || 'Unknown'}</strong> · Script: <strong>{ocr.detected_script || 'Unknown'}</strong> · Avg OCR Confidence: <strong>{ocr.average_confidence !== null && ocr.average_confidence !== undefined ? `${ocr.average_confidence.toFixed(1)}%` : 'N/A'}</strong>
                </p>
                <div className="vs-table-wrap">
                  <table className="vs-table">
                    <thead>
                      <tr>
                        <th>Field</th>
                        <th>Extracted Value (Masked)</th>
                        <th>Confidence</th>
                        <th>Extraction</th>
                        <th>Validation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(ocr.fields || []).map((f, idx) => (
                        <tr key={`${f.field_name}-${idx}`}>
                          <td><strong>{f.field_label}</strong></td>
                          <td>{f.value || 'NOT DETECTED'}</td>
                          <td>{f.confidence !== null && f.confidence !== undefined ? `${f.confidence.toFixed(1)}%` : '—'}</td>
                          <td>{f.extraction_status}</td>
                          <td>{f.validation_status}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </>
            )}
          </section>

          {/* 6. Document Validation */}
          <section className="vs-card vs-rep__section">
            <div className="vs-rep__sec-head">
              <h3>5. Document Validation</h3>
              <span className="vs-rep__muted">
                Total: {val.total_rules || 0} · Passed: {val.passed || 0} · Failed: {val.failed || 0} · Review: {val.needs_review || 0} · Warnings: {val.warnings || 0}
              </span>
            </div>
            {(val.rules || []).length === 0 ? (
              <p className="vs-rep__muted">No validation rules evaluated yet for this case.</p>
            ) : (
              <div className="vs-table-wrap">
                <table className="vs-table">
                  <thead>
                    <tr>
                      <th>Rule</th>
                      <th>Status</th>
                      <th>Severity</th>
                      <th>Explanation</th>
                    </tr>
                  </thead>
                  <tbody>
                    {val.rules.map((r) => (
                      <tr key={r.id}>
                        <td><strong>{r.rule_label}</strong></td>
                        <td>
                          <span className={`vs-rep__pill is-${toneForStatus(r.validation_status)}`}>
                            {r.validation_status}
                          </span>
                        </td>
                        <td>{r.severity}</td>
                        <td>{r.explanation}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* 7. Forensic Tampering Analysis */}
          <section className="vs-card vs-rep__section">
            <div className="vs-rep__sec-head">
              <h3>6. Forensic Tampering Analysis</h3>
              <span className={`vs-rep__pill is-${toneForStatus(forensics.status)}`}>
                {String(forensics.status || '').replaceAll('_', ' ')}
              </span>
            </div>
            {!forensics.available ? (
              <p className="vs-rep__muted">Forensic tampering analysis has not produced usable evidence yet for this screening.</p>
            ) : (
              <>
                <p className="vs-rep__muted">
                  Engine: <strong>{forensics.engine_version || 'verishield-forensics'}</strong>
                  {forensics.analyzed_page ? ` · Page ${forensics.analyzed_page}` : ''}
                </p>
                <div className="vs-table-wrap">
                  <table className="vs-table">
                    <thead>
                      <tr>
                        <th>Technique</th>
                        <th>Status</th>
                        <th>Severity</th>
                        <th>Description</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(forensics.techniques || []).map((t, idx) => (
                        <tr key={`${t.detection_type}-${idx}`}>
                          <td><strong>{String(t.detection_type || '').replaceAll('_', ' ')}</strong></td>
                          <td>
                            <span className={`vs-rep__pill is-${toneForStatus(t.status)}`}>
                              {String(t.status || '').replaceAll('_', ' ')}
                            </span>
                          </td>
                          <td>{t.severity}</td>
                          <td>{t.description}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                {forensics.ai_forensic && (
                  <p className="vs-rep__note">
                    <strong>AI Localization ({forensics.ai_forensic.model_name} {forensics.ai_forensic.model_version}):</strong>{' '}
                    {forensics.ai_forensic.assessment} (page {forensics.ai_forensic.page_num}). {forensics.ai_forensic.raw_score_note}
                  </p>
                )}
              </>
            )}
            <p className="vs-rep__disclaimer">{forensics.disclaimer}</p>
          </section>

          {/* 8. Biometric Verification */}
          <section className="vs-card vs-rep__section">
            <div className="vs-rep__sec-head">
              <h3>7. Biometric Face Verification</h3>
              <span className={`vs-rep__pill is-${toneForStatus(bio.status)}`}>
                {String(bio.status || '').replaceAll('_', ' ')}
              </span>
            </div>
            {!bio.available ? (
              <p className="vs-rep__muted">Face verification has not been executed for this screening case.</p>
            ) : (
              <>
                <div className="vs-rep__kv-grid">
                  <div><span>Model</span><strong>{bio.model_name || 'N/A'}</strong></div>
                  <div><span>Document / Selfie Faces</span><strong>{bio.document_face_count} / {bio.selfie_face_count}</strong></div>
                  <div><span>Raw Cosine Similarity</span><strong>{bio.similarity_score !== null && bio.similarity_score !== undefined ? Number(bio.similarity_score).toFixed(4) : 'N/A'}</strong></div>
                  <div><span>Calibration</span><strong>{bio.calibration_status}</strong></div>
                  <div><span>Similarity Interpretation</span><strong>{bio.similarity_interpretation}</strong></div>
                  <div><span>Image Quality</span><strong>Doc: {bio.document_quality_label} · Selfie: {bio.selfie_quality_label}</strong></div>
                  <div><span>Liveness / Anti-Spoofing</span><strong>{bio.liveness_display_status}</strong></div>
                  <div><span>Officer Review</span><strong>{bio.officer_decision_label}{bio.reviewed_by_name ? ` (${bio.reviewed_by_name})` : ''}</strong></div>
                </div>
                {(bio.check_breakdown || []).length > 0 && (
                  <div className="vs-table-wrap" style={{ marginTop: '10px' }}>
                    <table className="vs-table">
                      <thead>
                        <tr>
                          <th>Biometric Check</th>
                          <th>Status</th>
                          <th>Detail</th>
                        </tr>
                      </thead>
                      <tbody>
                        {bio.check_breakdown.map((ch) => (
                          <tr key={ch.check}>
                            <td><strong>{ch.label}</strong></td>
                            <td>
                              <span className={`vs-rep__pill is-${toneForStatus(ch.status)}`}>
                                {String(ch.status || '').replaceAll('_', ' ')}
                              </span>
                            </td>
                            <td>{ch.note}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
                <p className="vs-rep__disclaimer">{bio.probability_disclaimer}</p>
              </>
            )}
          </section>

          {/* 9. Composite Risk Assessment */}
          <section className="vs-card vs-rep__section">
            <div className="vs-rep__sec-head">
              <h3>8. Composite Risk Assessment</h3>
              {risk.available && (
                <span className="vs-rep__muted">v{risk.version} · {risk.scoring_version}</span>
              )}
            </div>
            {!risk.available ? (
              <p className="vs-rep__muted">Composite risk assessment has not been calculated yet. Visit Step 7 to calculate.</p>
            ) : (
              <>
                <div className="vs-table-wrap">
                  <table className="vs-table">
                    <thead>
                      <tr>
                        <th>Component</th>
                        <th>Weight</th>
                        <th>Score</th>
                        <th>Contrib.</th>
                        <th>Completeness</th>
                        <th>Explanation</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(risk.component_breakdown || []).map((c) => (
                        <tr key={c.component}>
                          <td><strong>{c.label}</strong></td>
                          <td>{Math.round(Number(c.configured_weight || 0) * 100)}%</td>
                          <td>{c.score !== null && c.score !== undefined ? Number(c.score).toFixed(1) : 'N/A'}</td>
                          <td>{c.weighted_contribution !== null && c.weighted_contribution !== undefined ? `+${Number(c.weighted_contribution).toFixed(1)}` : 'Excl.'}</td>
                          <td>{String(c.evidence_completeness || c.evidence_status).replaceAll('_', ' ')}</td>
                          <td>{c.explanation}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
                <p className="vs-rep__disclaimer">{risk.coverage_definition}</p>
              </>
            )}
          </section>

          {/* 10. Officer Decision & Audit Trail */}
          <section className="vs-card vs-rep__section">
            <div className="vs-rep__sec-head">
              <h3>9. Officer Decision &amp; Audit Trail</h3>
              <span className={`vs-rep__pill is-${toneForStatus(decision.overall_decision || decision.decision)}`}>
                {decision.overall_decision || decision.decision || 'PENDING HUMAN REVIEW'}
              </span>
            </div>
            <div className="vs-rep__kv-grid">
              <div>
                <span>Overall Screening Decision</span>
                <strong>{decision.overall_decision || decision.decision || 'PENDING HUMAN REVIEW'}</strong>
              </div>
              <div>
                <span>Biometric Officer Review Decision</span>
                <strong>
                  {decision.biometric_review?.decision || bio.officer_decision || 'NOT STARTED'}
                  {decision.biometric_review?.reviewed_by_name ? ` (${decision.biometric_review.reviewed_by_name})` : ''}
                </strong>
              </div>
              <div><span>Case Reviewing Officer</span><strong>{decision.reviewed_by_name || 'Pending human review'}</strong></div>
              <div><span>Case Decision Timestamp</span><strong>{decision.timestamp ? new Date(decision.timestamp).toLocaleString() : '—'}</strong></div>
              <div><span>Case Review Notes</span><strong>{decision.notes || 'None recorded'}</strong></div>
              <div><span>Decision Source</span><strong>{decision.overall_decision_recorded ? decision.source : 'Case-level review pending'}</strong></div>
            </div>
            <div className="vs-table-wrap" style={{ marginTop: '12px' }}>
              <table className="vs-table">
                <thead>
                  <tr>
                    <th>Timestamp</th>
                    <th>Audit Event</th>
                    <th>Actor</th>
                    <th>Entity</th>
                  </tr>
                </thead>
                <tbody>
                  {auditTrail.slice(0, 15).map((ev) => (
                    <tr key={ev.id}>
                      <td>{ev.timestamp ? new Date(ev.timestamp).toLocaleString() : '—'}</td>
                      <td><strong>{ev.event_type}</strong></td>
                      <td>{ev.actor}</td>
                      <td>{ev.entity_type}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          {/* 11. Limitations & Disclaimers */}
          <section className="vs-card vs-rep__section vs-rep__disclaimer-card">
            <h3>10. Limitations &amp; Disclaimers</h3>
            <ul>
              {limitations.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          </section>
        </div>
      ) : null}

      <div className="vs-workflow-footer no-print">
        <Button variant="secondary" onClick={() => navigate('/screening/risk-assessment')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Risk Assessment</span>
        </Button>
        <Button variant="primary" onClick={() => navigate('/history')}>
          <FileText size={16} aria-hidden="true" />
          <span>View Screening History</span>
        </Button>
      </div>

      <Modal open={historyOpen} title="Report Generation & Export History" onClose={() => setHistoryOpen(false)}>
        <ul className="vs-rep__history-list">
          {history.map((h) => (
            <li key={h.id}>
              <div>
                <strong>{h.report_id}</strong> · v{h.version} ({h.report_format})
                <small>
                  {h.risk_index !== null && h.risk_index !== undefined ? `${h.risk_index}/100` : 'N/A'} · {h.risk_classification} · {new Date(h.created_at).toLocaleString()}
                </small>
                {h.filename && <small>File: {h.filename}</small>}
                {h.pdf_sha256 && <small>SHA-256: <code>{h.pdf_sha256.slice(0, 24)}…</code></small>}
              </div>
              <Button size="sm" variant="secondary" onClick={() => handleRedownload(h)}>
                <Download size={12} aria-hidden="true" />
                <span>Download</span>
              </Button>
            </li>
          ))}
        </ul>
      </Modal>
    </DashboardLayout>
  );
}
