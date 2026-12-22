import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FolderSearch,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  User,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import PrivatePersonPhoto from '../../common/components/PrivatePersonPhoto/PrivatePersonPhoto';
import { fetchCaseDetailsBundle } from '../../services/caseService';
import { downloadScreeningReportPdf } from '../../services/reportService';
import { reviewWatchlistMatch, runWatchlistCheckForScreening } from '../../services/watchlistService';
import { useScreening } from '../../hooks/useScreening';
import './CaseDetails.css';

const TABS = [
  { id: 'overview', label: 'Overview' },
  { id: 'ocr', label: 'OCR & Validation' },
  { id: 'forensics', label: 'Forensics' },
  { id: 'biometrics', label: 'Face Verification' },
  { id: 'risk', label: 'Risk & Report' },
  { id: 'watchlist', label: 'Watchlist' },
  { id: 'audit', label: 'Audit Trail' },
];

export default function CaseDetails() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { addToast } = useScreening();

  const [bundle, setBundle] = useState(null);
  const [loading, setLoading] = useState(true);
  const [errorState, setErrorState] = useState(null);
  const [activeTab, setActiveTab] = useState('overview');
  const [pdfBusy, setPdfBusy] = useState(false);
  const [wlBusy, setWlBusy] = useState(false);

  const loadBundle = useCallback(async () => {
    if (!id) {
      setErrorState({ code: 404, message: 'No case identifier provided.' });
      setLoading(false);
      return;
    }
    setLoading(true);
    setErrorState(null);
    try {
      const data = await fetchCaseDetailsBundle(id);
      setBundle(data);
    } catch (err) {
      setBundle(null);
      setErrorState({
        code: err?.status || 404,
        message: err?.message || `Case ${id} was not found.`,
      });
    } finally {
      setLoading(false);
    }
  }, [id]);

  useEffect(() => {
    loadBundle();
  }, [loadBundle]);

  const caseItem = bundle?.caseItem || null;
  const details = bundle?.details || null;
  const wlMatches = bundle?.watchlistMatches || [];

  const handleDownloadPdf = async () => {
    if (!caseItem?.backendId) return;
    setPdfBusy(true);
    try {
      const res = await downloadScreeningReportPdf(caseItem.backendId, caseItem.id);
      addToast({ type: 'success', title: 'PDF Downloaded', message: `${res.filename} (${(res.size / 1024).toFixed(1)} KB)` });
    } catch (err) {
      addToast({ type: 'error', title: 'PDF Failed', message: err?.message || 'Unable to generate PDF report.' });
    } finally {
      setPdfBusy(false);
    }
  };

  const handleRunWatchlist = async () => {
    if (!caseItem?.backendId) return;
    setWlBusy(true);
    try {
      const res = await runWatchlistCheckForScreening(caseItem.backendId);
      addToast({
        type: res.checked_match_count > 0 ? 'warning' : 'success',
        title: 'Watchlist Check Complete',
        message: `${res.checked_match_count} potential match(es) found against active alerts.`,
      });
      await loadBundle();
    } catch (err) {
      addToast({ type: 'error', title: 'Check Failed', message: err?.message || 'Unable to run watchlist check.' });
    } finally {
      setWlBusy(false);
    }
  };

  const handleReviewMatch = async (matchId, review_status) => {
    const notes = review_status === 'CONFIRMED'
      ? 'Confirmed match after officer review.'
      : 'Dismissed as false positive after officer review.';
    try {
      await reviewWatchlistMatch(matchId, { review_status, notes });
      addToast({ type: 'info', title: 'Match Updated', message: `Watchlist match marked ${review_status}.` });
      await loadBundle();
    } catch (err) {
      addToast({ type: 'error', title: 'Review Failed', message: err?.message || 'Unable to update match review.' });
    }
  };

  if (loading) {
    return (
      <DashboardLayout
        title="Loading"
        accentTitle="Case"
        subtitle="Retrieving persisted screening evidence from the database..."
        breadcrumbs={[
          { label: 'Workspace', path: '/dashboard' },
          { label: 'Cases', path: '/cases' },
          { label: id || '' },
        ]}
        bannerIcon={FolderSearch}
      >
        <section className="vs-card vs-case__panel">
          <p>Loading case {id}...</p>
        </section>
      </DashboardLayout>
    );
  }

  if (!caseItem || errorState) {
    return (
      <DashboardLayout
        title={errorState?.code === 403 ? 'Access' : 'Case'}
        accentTitle={errorState?.code === 403 ? 'Denied' : 'Not Found'}
        subtitle="The requested screening case could not be opened."
        breadcrumbs={[
          { label: 'Workspace', path: '/dashboard' },
          { label: 'Cases', path: '/cases' },
          { label: id || 'Unknown' },
        ]}
        bannerIcon={FolderSearch}
      >
        <section className="vs-card vs-case__panel">
          <h2>Case {id} — {errorState?.code === 403 ? 'Access Denied' : 'Not Found'}</h2>
          <p>{errorState?.message || 'Verify the case identifier and try again.'}</p>
          <div style={{ display: 'flex', gap: '10px' }}>
            <Button variant="primary" onClick={() => navigate('/cases')}>
              <ArrowLeft size={15} aria-hidden="true" />
              <span>Return to Cases</span>
            </Button>
            <Button variant="secondary" onClick={() => navigate('/history')}>
              <span>Screening History</span>
            </Button>
          </div>
        </section>
      </DashboardLayout>
    );
  }

  const ocr = details?.ocr || {};
  const val = details?.validation || {};
  const forensics = details?.forensics || {};
  const bio = details?.biometrics || {};
  const risk = details?.risk_assessment || {};
  const decision = details?.officer_decision || {};
  const auditTrail = details?.audit_trail || [];

  return (
    <DashboardLayout
      title="Case"
      accentTitle="Details"
      subtitle="Database-backed view linking document, OCR, forensics, biometrics, risk, watchlist, and audit trail."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Cases', path: '/cases' },
        { label: caseItem.id },
      ]}
      bannerIcon={FolderSearch}
      headerActions={
        <>
          <Button variant="secondary" size="sm" onClick={() => navigate('/cases')}>
            <ArrowLeft size={14} aria-hidden="true" />
            <span>Back to Cases</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={loadBundle}>
            <RefreshCw size={14} aria-hidden="true" />
            <span>Refresh</span>
          </Button>
          <Button variant="primary" size="sm" onClick={handleDownloadPdf} disabled={pdfBusy}>
            <Download size={14} aria-hidden="true" />
            <span>{pdfBusy ? 'Generating PDF...' : 'Download PDF Report'}</span>
          </Button>
        </>
      }
    >
      {/* Header Strip */}
      <section className="vs-card vs-card--glow-blue vs-case__header-card">
        <div className="vs-case__id-block">
          <div className="vs-case__id-row">
            <h2>{caseItem.id}</h2>
            <RiskBadge level={caseItem.status} />
            {caseItem.isStaleRisk && <RiskBadge level="Warning" label="Stale Risk" />}
          </div>
          <div className="vs-case__dates">
            <span><Calendar size={14} aria-hidden="true" /> Screened: {caseItem.screenedAt}</span>
            <span><Clock size={14} aria-hidden="true" /> Updated: {caseItem.updatedAt}</span>
            <span><User size={14} aria-hidden="true" /> Officer: {caseItem.officer}</span>
          </div>
        </div>
        <div className="vs-case__metrics-strip">
          <div className="vs-case__score-pill">
            <span>Risk Index</span>
            <strong>{caseItem.riskScore !== null ? `${caseItem.riskScore.toFixed(1)}/100` : 'N/A'}</strong>
            <RiskBadge level={caseItem.riskLevel} label={caseItem.riskLevel} />
          </div>
          <div className="vs-case__decision-pill">
            <span>Overall Officer Decision</span>
            <RiskBadge level={caseItem.decision} />
          </div>
        </div>
      </section>

      <nav className="vs-tabs" aria-label="Case sections">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`vs-tab ${activeTab === t.id ? 'is-active' : ''}`}
            onClick={() => setActiveTab(t.id)}
          >
            {t.label}
            {t.id === 'watchlist' && wlMatches.length > 0 ? ` (${wlMatches.length})` : ''}
          </button>
        ))}
      </nav>

      {activeTab === 'overview' && (
        <div className="vs-case__grid">
          <section className="vs-card vs-card--glow-blue vs-case__panel">
            <div className="vs-card-head__title">
              <User size={18} aria-hidden="true" />
              <h3>Subject &amp; Document Information</h3>
            </div>
            <div className="vs-case__subject">
              <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '6px' }}>
                <PrivatePersonPhoto
                  photoUrl={caseItem.photoUrl}
                  source={caseItem.photoSource}
                  alt={caseItem.subjectName}
                  size={104}
                  rounded="square"
                  thumb={false}
                />
                <small style={{ fontSize: '0.68rem', color: 'var(--muted-text)' }}>
                  {caseItem.photoSource === 'SELFIE'
                    ? 'Submitted Selfie'
                    : caseItem.photoSource === 'DOCUMENT_PORTRAIT'
                      ? 'Document Portrait'
                      : 'No photo available'}
                </small>
              </div>
              <dl className="vs-kv-list">
                <div><dt>Full Name</dt><dd>{caseItem.subjectName}</dd></div>
                <div><dt>Masked Doc No.</dt><dd>{caseItem.documentNumber}</dd></div>
                <div><dt>Document Type</dt><dd>{caseItem.documentType}</dd></div>
                <div><dt>Nationality</dt><dd>{caseItem.nationality}</dd></div>
                <div><dt>Date of Birth</dt><dd>{caseItem.dob}</dd></div>
                <div><dt>Expiry Date</dt><dd>{caseItem.expiryDate}</dd></div>
                <div><dt>Screening ID</dt><dd>{caseItem.backendId}</dd></div>
              </dl>
            </div>
          </section>

          <section className="vs-card vs-card--glow-purple vs-case__panel">
            <div className="vs-card-head__title">
              <ShieldCheck size={18} aria-hidden="true" />
              <h3>Module Statuses</h3>
            </div>
            <ul className="vs-case__results-list">
              {(details?.pipeline || []).map((stg) => (
                <li key={stg.key}>
                  <span>
                    <CheckCircle2 size={14} className={stg.status === 'COMPLETED' ? 'ok' : ''} /> {stg.label}
                  </span>
                  <RiskBadge level={stg.status === 'COMPLETED' ? 'Passed' : stg.status === 'FAILED' ? 'Failed' : 'Pending'} label={String(stg.status).replaceAll('_', ' ')} />
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}

      {activeTab === 'ocr' && (
        <section className="vs-card vs-case__panel">
          <h3>OCR Extraction &amp; Validation</h3>
          {!ocr.available ? (
            <p className="vs-case__empty-note">OCR extraction has not been completed for this screening.</p>
          ) : (
            <div className="vs-table-wrap">
              <table className="vs-table">
                <thead><tr><th>Field</th><th>Value (Masked)</th><th>Conf.</th><th>Extraction</th></tr></thead>
                <tbody>
                  {(ocr.fields || []).map((f, i) => (
                    <tr key={`${f.field_name}-${i}`}>
                      <td><strong>{f.field_label}</strong></td>
                      <td>{f.value || 'NOT DETECTED'}</td>
                      <td>{f.confidence !== null && f.confidence !== undefined ? `${Number(f.confidence).toFixed(1)}%` : '—'}</td>
                      <td>{f.extraction_status}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <h4 style={{ marginTop: '16px' }}>Validation Rules ({val.passed || 0}/{val.total_rules || 0} passed)</h4>
          {(val.rules || []).length === 0 ? (
            <p className="vs-case__empty-note">No validation rules run yet.</p>
          ) : (
            <div className="vs-table-wrap">
              <table className="vs-table">
                <thead><tr><th>Rule</th><th>Status</th><th>Severity</th><th>Explanation</th></tr></thead>
                <tbody>
                  {val.rules.map((r) => (
                    <tr key={r.id}>
                      <td><strong>{r.rule_label}</strong></td>
                      <td><RiskBadge level={r.validation_status === 'PASS' ? 'Passed' : r.validation_status === 'FAIL' ? 'Failed' : 'Pending'} label={r.validation_status} /></td>
                      <td>{r.severity}</td>
                      <td>{r.explanation}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {activeTab === 'forensics' && (
        <section className="vs-card vs-case__panel">
          <h3>Forensic Tampering Analysis</h3>
          {!forensics.available ? (
            <p className="vs-case__empty-note">Forensic analysis has not been run yet for this case.</p>
          ) : (
            <>
              <div className="vs-table-wrap">
                <table className="vs-table">
                  <thead><tr><th>Technique</th><th>Status</th><th>Severity</th><th>Observation</th></tr></thead>
                  <tbody>
                    {(forensics.techniques || []).map((t, i) => (
                      <tr key={`${t.detection_type}-${i}`}>
                        <td><strong>{t.detection_type}</strong></td>
                        <td>{t.status}</td>
                        <td>{t.severity}</td>
                        <td>{t.description}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {forensics.ai_forensic && (
                <p style={{ marginTop: '12px', fontSize: '0.84rem' }}>
                  <strong>AI Localization ({forensics.ai_forensic.model_name}):</strong> {forensics.ai_forensic.assessment} (page {forensics.ai_forensic.page_num}). {forensics.ai_forensic.raw_score_note}
                </p>
              )}
            </>
          )}
        </section>
      )}

      {activeTab === 'biometrics' && (
        <section className="vs-card vs-case__panel">
          <h3>Face Verification &amp; Officer Review</h3>
          {!bio.available ? (
            <p className="vs-case__empty-note">Face verification has not been executed for this case.</p>
          ) : (
            <div className="vs-case__subject">
              <PrivatePersonPhoto
                photoUrl={caseItem.photoUrl}
                source={caseItem.photoSource}
                alt={caseItem.subjectName}
                size={120}
                rounded="square"
                thumb={false}
              />
              <dl className="vs-kv-list">
                <div><dt>Raw Cosine Similarity</dt><dd>{bio.similarity_score !== null ? Number(bio.similarity_score).toFixed(4) : 'N/A'}</dd></div>
                <div><dt>Interpretation</dt><dd>{bio.similarity_interpretation}</dd></div>
                <div><dt>Calibration</dt><dd>{bio.calibration_status}</dd></div>
                <div><dt>Image Quality</dt><dd>Doc: {bio.document_quality_label} · Selfie: {bio.selfie_quality_label}</dd></div>
                <div><dt>Liveness</dt><dd>{bio.liveness_display_status}</dd></div>
                <div><dt>Biometric Review Decision</dt><dd>{bio.officer_decision_label}{bio.reviewed_by_name ? ` (${bio.reviewed_by_name})` : ''}</dd></div>
              </dl>
            </div>
          )}
        </section>
      )}

      {activeTab === 'risk' && (
        <section className="vs-card vs-case__panel">
          <div className="vs-card-head">
            <h3>Composite Risk Assessment &amp; Decision</h3>
            <Button size="sm" variant="secondary" onClick={handleDownloadPdf} disabled={pdfBusy}>
              <Download size={13} aria-hidden="true" />
              <span>PDF Report</span>
            </Button>
          </div>
          {!risk.available ? (
            <p className="vs-case__empty-note">Risk assessment has not been calculated yet.</p>
          ) : (
            <dl className="vs-kv-list" style={{ maxWidth: '720px' }}>
              <div><dt>Risk Index</dt><dd>{risk.risk_index !== null ? `${Number(risk.risk_index).toFixed(1)}/100` : 'N/A'} ({risk.risk_classification})</dd></div>
              <div><dt>Scoring Version</dt><dd>{risk.scoring_version}</dd></div>
              <div><dt>Evidence Coverage</dt><dd>{Number(risk.evidence_coverage || 0).toFixed(1)}%</dd></div>
              <div><dt>Recommendation</dt><dd>{risk.recommendation}</dd></div>
              <div><dt>Overall Case Decision</dt><dd>{decision.overall_decision || decision.decision}</dd></div>
              <div><dt>Biometric Review</dt><dd>{decision.biometric_review?.decision || 'NOT STARTED'}</dd></div>
            </dl>
          )}
        </section>
      )}

      {activeTab === 'watchlist' && (
        <section className="vs-card vs-case__panel">
          <div className="vs-card-head">
            <h3>
              <ShieldAlert size={16} aria-hidden="true" /> Watchlist Cross-Check
            </h3>
            <Button variant="primary" size="sm" onClick={handleRunWatchlist} disabled={wlBusy}>
              <RefreshCw size={14} aria-hidden="true" />
              <span>{wlBusy ? 'Checking...' : 'Run Watchlist Check'}</span>
            </Button>
          </div>
          {wlMatches.length === 0 ? (
            <p className="vs-case__empty-note">No matches recorded against active watchlist alerts.</p>
          ) : (
            <div className="vs-case__findings">
              {wlMatches.map((m) => (
                <div key={m.id} className="vs-case__finding-item">
                  <div className="vs-case__finding-top">
                    <strong>{m.watchlist_id} — {m.subject_name} ({m.document_number_masked || 'Name-only'})</strong>
                    <RiskBadge level={m.severity === 'MEDIUM' ? 'Medium' : 'High'} label={m.match_type.replaceAll('_', ' ')} />
                  </div>
                  <p>{m.explanation}</p>
                  <small>Similarity: {m.similarity_score.toFixed(2)} · Review Status: {m.review_status}</small>
                  {m.review_status === 'PENDING_REVIEW' && (
                    <div style={{ display: 'flex', gap: '8px', marginTop: '8px' }}>
                      <Button size="sm" variant="primary" onClick={() => handleReviewMatch(m.id, 'CONFIRMED')}>Confirm</Button>
                      <Button size="sm" variant="secondary" onClick={() => handleReviewMatch(m.id, 'DISMISSED')}>Dismiss</Button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      {activeTab === 'audit' && (
        <section className="vs-card vs-case__panel">
          <h3>Audit Trail ({auditTrail.length})</h3>
          {auditTrail.length === 0 ? (
            <p className="vs-case__empty-note">No audit records available.</p>
          ) : (
            <div className="vs-table-wrap">
              <table className="vs-table">
                <thead><tr><th>Timestamp</th><th>Event</th><th>Actor</th><th>Entity</th></tr></thead>
                <tbody>
                  {auditTrail.map((ev) => (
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
          )}
          <div style={{ marginTop: '12px' }}>
            <Button variant="secondary" size="sm" onClick={() => navigate('/screening/report')}>
              <ExternalLink size={13} aria-hidden="true" />
              <span>Open Full Screening Report</span>
            </Button>
          </div>
        </section>
      )}

      {activeTab === 'overview' && wlMatches.length > 0 && (
        <div className="vs-status-banner is-warning" role="alert" style={{ marginTop: '16px' }}>
          <AlertTriangle size={16} aria-hidden="true" />
          <span>{wlMatches.length} potential watchlist match(es) require officer review in the Watchlist tab.</span>
        </div>
      )}
    </DashboardLayout>
  );
}
