import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Clock,
  Download,
  ExternalLink,
  FileSearch,
  Layers,
  MinusCircle,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  XCircle,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import { useScreening } from '../../hooks/useScreening';
import {
  calculateRiskAssessment,
  fetchLatestRiskAssessment,
  submitRiskAssessmentReview,
} from '../../services/riskAssessmentService';
import { downloadScreeningReportPdf } from '../../services/reportService';
import './RiskAssessment.css';

const MODULE_ROUTES = {
  VALIDATION: '/screening/validation',
  OCR: '/screening/ocr',
  FORENSICS: '/screening/tampering',
  BIOMETRICS: '/screening/face-verification',
};

function formatRiskError(err, fallback) {
  const status = err?.response?.status;
  const msg = err?.response?.data?.message || err?.message;
  if (status === 401) return 'Authentication required (401). Please sign in again.';
  if (status === 403) return 'Access denied (403) for this screening case.';
  if (status === 404) return msg || 'Risk assessment resource was not found (404).';
  return msg || fallback;
}

function toneForClassification(cls) {
  const c = String(cls || '').toUpperCase();
  if (c === 'LOW') return 'success';
  if (c === 'MODERATE') return 'warning';
  if (c === 'HIGH' || c === 'CRITICAL') return 'danger';
  return 'neutral';
}

function gaugeStrokeColor(cls) {
  const c = String(cls || '').toUpperCase();
  if (c === 'LOW') return '#34d399';
  if (c === 'MODERATE') return '#fbbf24';
  if (c === 'HIGH') return '#fb923c';
  if (c === 'CRITICAL') return '#f87171';
  return '#64748b';
}

function toneForCoverage(state) {
  const s = String(state || '').toLowerCase();
  if (s === 'completed') return 'success';
  if (s === 'partial') return 'warning';
  if (s === 'failed') return 'danger';
  return 'neutral';
}

function labelForCoverage(state) {
  const s = String(state || '').toLowerCase();
  if (s === 'completed') return 'Completed';
  if (s === 'partial') return 'Partially completed';
  if (s === 'failed') return 'Failed';
  if (s === 'not_run') return 'Not run';
  return 'Unavailable';
}

function toneForSeverity(sev) {
  const s = String(sev || '').toUpperCase();
  if (s === 'CRITICAL' || s === 'HIGH') return 'danger';
  if (s === 'MEDIUM') return 'warning';
  if (s === 'LOW') return 'info';
  return 'neutral';
}

function toneForDecision(decision) {
  const d = String(decision || 'PENDING').toUpperCase();
  if (d === 'APPROVED') return 'success';
  if (d === 'REJECTED') return 'danger';
  return 'warning';
}

function CoverageIcon({ tone }) {
  if (tone === 'success') return <CheckCircle2 size={14} aria-hidden="true" />;
  if (tone === 'danger') return <XCircle size={14} aria-hidden="true" />;
  if (tone === 'warning') return <AlertTriangle size={14} aria-hidden="true" />;
  return <MinusCircle size={14} aria-hidden="true" />;
}

export default function RiskAssessment() {
  const navigate = useNavigate();
  const { workflowData, uploadedFile, cases } = useScreening();

  const documentId = uploadedFile?.documentId || workflowData.id || null;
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

  const [assessment, setAssessment] = useState(null);
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(false);
  const [calculating, setCalculating] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const [reviewNotes, setReviewNotes] = useState('');
  const [reviewSaving, setReviewSaving] = useState(false);
  const [reviewMessage, setReviewMessage] = useState('');
  const [reviewError, setReviewError] = useState('');
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [pdfBusy, setPdfBusy] = useState(false);
  const [pdfNotice, setPdfNotice] = useState('');

  const loadLatest = useCallback(async () => {
    if (!screeningId) return;
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await fetchLatestRiskAssessment(screeningId);
      setAssessment(data?.assessment || null);
      setHistory(Array.isArray(data?.history) ? data.history : []);
      if (data?.assessment?.officer_review_notes) {
        setReviewNotes(data.assessment.officer_review_notes);
      }
    } catch (err) {
      setErrorMsg(formatRiskError(err, 'Unable to load risk assessment.'));
    } finally {
      setLoading(false);
    }
  }, [screeningId]);

  useEffect(() => {
    loadLatest();
  }, [loadLatest]);

  const handleCalculate = async () => {
    if (!screeningId) return;
    setCalculating(true);
    setErrorMsg('');
    setReviewMessage('');
    setReviewError('');
    try {
      const data = await calculateRiskAssessment(screeningId);
      const next = data?.assessment || null;
      setAssessment(next);
      setReviewNotes(next?.officer_review_notes || '');
      const latestData = await fetchLatestRiskAssessment(screeningId);
      setHistory(Array.isArray(latestData?.history) ? latestData.history : []);
    } catch (err) {
      setErrorMsg(formatRiskError(err, 'Unable to calculate risk assessment.'));
    } finally {
      setCalculating(false);
    }
  };

  const handleReview = async (decision) => {
    if (!assessment?.id) return;
    const trimmed = reviewNotes.trim();
    setReviewError('');
    setReviewMessage('');
    if (!trimmed) {
      setReviewError('Written officer notes are required before recording a risk decision.');
      return;
    }
    setReviewSaving(true);
    try {
      const data = await submitRiskAssessmentReview(assessment.id, {
        decision,
        notes: trimmed,
      });
      setAssessment(data?.assessment || assessment);
      setReviewMessage(`Officer decision recorded: ${decision} (risk index preserved).`);
    } catch (err) {
      setReviewError(formatRiskError(err, 'Unable to record officer risk decision.'));
    } finally {
      setReviewSaving(false);
    }
  };

  const handleDownloadPdf = async () => {
    if (!screeningId) return;
    setPdfBusy(true);
    setErrorMsg('');
    setPdfNotice('');
    try {
      const result = await downloadScreeningReportPdf(screeningId, assessment?.case_number);
      const shortHash = result.sha256 ? ` · SHA-256: ${result.sha256.slice(0, 12)}…` : '';
      setPdfNotice(`Downloaded ${result.filename} (${(result.size / 1024).toFixed(1)} KB)${shortHash}`);
    } catch (err) {
      setErrorMsg(formatRiskError(err, 'Failed to download PDF report.'));
    } finally {
      setPdfBusy(false);
    }
  };

  const components = Array.isArray(assessment?.component_breakdown) ? assessment.component_breakdown : [];
  const findings = Array.isArray(assessment?.findings) ? assessment.findings : [];
  const hasIndex = assessment?.risk_index !== null && assessment?.risk_index !== undefined;
  const riskIndexValue = hasIndex ? Math.max(0, Math.min(100, Number(assessment.risk_index))) : 0;
  const classTone = toneForClassification(assessment?.risk_classification);
  const strokeColor = gaugeStrokeColor(assessment?.risk_classification);
  const arcLength = Math.PI * 86;
  const dashOffset = hasIndex ? arcLength * (1 - riskIndexValue / 100) : arcLength;
  const decisionTone = toneForDecision(assessment?.officer_review_decision);

  if (!documentId || !screeningId) {
    return (
      <DashboardLayout
        title="Risk"
        accentTitle="Assessment"
        subtitle="Explainable multi-module composite risk index and officer recommendations."
        breadcrumbs={[
          { label: 'Workspace', path: '/dashboard' },
          { label: 'Screening', path: '/screening/new' },
          { label: 'Risk Assessment' },
        ]}
        bannerIcon={ShieldAlert}
      >
        <ScreeningStepper currentStep={7} />
        <section className="vs-card vs-risk__empty">
          <h2>No Screening Case Staged</h2>
          <p>Upload a document and run screening modules before calculating composite risk.</p>
          <Button variant="primary" onClick={() => navigate('/screening/new')}>
            <span>Go to New Screening</span>
          </Button>
        </section>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout
      title="Risk"
      accentTitle="Assessment"
      subtitle="Explainable composite risk index derived strictly from persisted module evidence."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Risk Assessment' },
      ]}
      bannerIcon={ShieldAlert}
      headerActions={
        <>
          <Button
            variant="secondary"
            size="sm"
            onClick={handleDownloadPdf}
            disabled={pdfBusy || !assessment}
          >
            <Download size={14} aria-hidden="true" />
            <span>{pdfBusy ? 'Generating PDF...' : 'Download PDF'}</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setDetailsOpen(true)}
            disabled={!assessment}
          >
            <FileSearch size={14} aria-hidden="true" />
            <span>View Evidence Details</span>
          </Button>
          <Button
            variant="primary"
            size="sm"
            onClick={handleCalculate}
            disabled={calculating}
          >
            <RefreshCw size={14} aria-hidden="true" />
            <span>{calculating ? 'Calculating...' : assessment ? 'Recalculate Assessment' : 'Calculate Assessment'}</span>
          </Button>
        </>
      }
    >
      <ScreeningStepper currentStep={7} />

      {errorMsg && (
        <div className="vs-status-banner is-error" role="alert" style={{ marginBottom: '16px' }}>
          <AlertTriangle size={18} aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}
      {pdfNotice && (
        <div className="vs-status-banner is-success" role="status" style={{ marginBottom: '16px' }}>
          <CheckCircle2 size={18} aria-hidden="true" />
          <span>{pdfNotice}</span>
        </div>
      )}
      {assessment && (assessment.is_outdated_methodology || assessment.is_stale) && (
        <div className="vs-status-banner is-warning" role="alert" style={{ marginBottom: '16px' }}>
          <AlertTriangle size={18} aria-hidden="true" />
          <span>
            {assessment.is_outdated_methodology
              ? `This assessment used an earlier scoring methodology (${assessment.scoring_version}). Click Recalculate Assessment to update coverage & rules to ${assessment.current_scoring_version}.`
              : 'One or more screening modules were updated after this assessment was calculated. Click Recalculate Assessment for the latest result.'}
          </span>
        </div>
      )}

      {!assessment && !loading ? (
        <section className="vs-card vs-card--glow-blue vs-risk__empty">
          <ShieldAlert size={36} className="vs-risk__empty-icon" aria-hidden="true" />
          <h2>No Risk Assessment Calculated Yet</h2>
          <p>
            Click <strong>Calculate Assessment</strong> to compute an explainable, versioned
            composite risk index strictly from persisted validation, OCR, forensic, and biometric evidence.
          </p>
          <Button variant="primary" size="lg" onClick={handleCalculate} disabled={calculating}>
            <ShieldCheck size={16} aria-hidden="true" />
            <span>{calculating ? 'Calculating...' : 'Calculate Assessment'}</span>
          </Button>
        </section>
      ) : loading && !assessment ? (
        <section className="vs-card vs-risk__empty">
          <p>Loading latest persisted risk assessment...</p>
        </section>
      ) : assessment ? (
        <>
          {/* Top Overview + Recommendation Grid */}
          <div className="vs-risk__grid">
            {/* A. Assessment Overview & Semicircular Gauge */}
            <section className="vs-card vs-card--glow-blue vs-risk__gauge-card">
              <div className="vs-risk__head-row">
                <h2>Composite Risk Overview</h2>
                <span className="vs-risk__pill is-neutral">
                  v{assessment.version} · {assessment.scoring_version}
                </span>
              </div>

              <div className="vs-risk__gauge-wrap">
                <svg viewBox="0 0 220 124" className="vs-risk__arc" aria-label="Risk index gauge">
                  <path
                    d="M 24 106 A 86 86 0 0 1 196 106"
                    fill="none"
                    stroke="rgba(148, 163, 184, 0.2)"
                    strokeWidth="16"
                    strokeLinecap="round"
                  />
                  <path
                    d="M 24 106 A 86 86 0 0 1 196 106"
                    fill="none"
                    stroke={strokeColor}
                    strokeWidth="16"
                    strokeLinecap="round"
                    strokeDasharray={arcLength}
                    strokeDashoffset={dashOffset}
                    style={{ transition: 'stroke-dashoffset 0.55s ease' }}
                  />
                </svg>
                <div className="vs-risk__score-center">
                  <strong>
                    {hasIndex ? riskIndexValue.toFixed(1) : 'N/A'}
                    {hasIndex && <span>/100</span>}
                  </strong>
                  <small className={`vs-risk__class-badge is-${classTone}`}>
                    {String(assessment.risk_classification || '').replaceAll('_', ' ')}
                  </small>
                </div>
              </div>

              <div className="vs-risk__meta-grid">
                <div>
                  <span>Assessment Status</span>
                  <strong>{String(assessment.assessment_status || '').replaceAll('_', ' ')}</strong>
                </div>
                <div>
                  <span>Evidence Coverage</span>
                  <strong>{Number(assessment.evidence_coverage || 0).toFixed(1)}%</strong>
                </div>
                <div>
                  <span>Calculated At</span>
                  <strong>
                    <Clock size={12} aria-hidden="true" />{' '}
                    {new Date(assessment.created_at).toLocaleString()}
                  </strong>
                </div>
                <div>
                  <span>Case Number</span>
                  <strong>{assessment.case_number || '—'}</strong>
                </div>
              </div>

              <p className="vs-risk__explanation">{assessment.explanation}</p>
              <p className="vs-risk__disclaimer">
                {assessment.disclaimer ||
                  'Risk index is an explainable screening aid, not a probability of fraud or a final identity decision.'}
              </p>
            </section>

            {/* E. Officer Recommendation & D. Evidence Coverage */}
            <div className="vs-risk__right-stack">
              <section className="vs-card vs-card--glow-purple vs-risk__rec-card">
                <div className="vs-risk__head-row">
                  <h2>Officer Recommendation</h2>
                  <span className={`vs-risk__pill is-${classTone === 'neutral' ? 'warning' : classTone}`}>
                    Decoupled Rules
                  </span>
                </div>
                <div className="vs-risk__meta-grid" style={{ gridTemplateColumns: '1fr', gap: '8px' }}>
                  <div>
                    <span>1. Numerical Risk Category</span>
                    <strong>
                      {String(assessment.risk_classification || '').replaceAll('_', ' ')}
                      {hasIndex ? ` (${riskIndexValue.toFixed(1)}/100)` : ''}
                    </strong>
                  </div>
                  <div>
                    <span>2. Mandatory Review Triggers</span>
                    {(assessment.evidence_summary?.recommendation_triggers || []).length > 0 ? (
                      <ul className="vs-risk__limitations" style={{ marginTop: '4px' }}>
                        {assessment.evidence_summary.recommendation_triggers.map((t, i) => (
                          <li key={i}>{t}</li>
                        ))}
                      </ul>
                    ) : (
                      <strong>None triggered across evaluated modules</strong>
                    )}
                  </div>
                </div>
                <div className={`vs-risk__rec-banner is-${assessment.recommendation === 'STANDARD REVIEW' ? 'success' : String(assessment.recommendation || '').includes('SECONDARY') ? 'danger' : 'warning'}`}>
                  <ShieldAlert size={18} aria-hidden="true" />
                  <strong>{assessment.recommendation || 'STANDARD REVIEW'}</strong>
                </div>
                <p className="vs-risk__explanation">{assessment.recommendation_explanation}</p>
                <p className="vs-risk__rec-note">
                  Recommendations are explainable screening aids only and never automatically approve or reject a person.
                </p>
              </section>

              <section className="vs-card vs-risk__dist-card">
                <div className="vs-risk__head-row">
                  <h2>
                    <Layers size={16} aria-hidden="true" /> Evidence Coverage
                  </h2>
                  <span className="vs-risk__pill is-neutral">
                    {assessment.evidence_summary?.coverage_numerator !== undefined
                      ? `${Number(assessment.evidence_summary.coverage_numerator).toFixed(2)} / ${Number(assessment.evidence_summary.coverage_denominator || 1).toFixed(2)} wt`
                      : `${assessment.evidence_summary?.eligible_modules ?? 0} / ${assessment.evidence_summary?.total_modules ?? 4} eligible`}
                  </span>
                </div>
                <div className="vs-risk__coverage-bar">
                  <div
                    className="vs-risk__coverage-fill"
                    style={{ width: `${Math.max(0, Math.min(100, Number(assessment.evidence_coverage || 0)))}%` }}
                  />
                </div>
                {(assessment.evidence_summary?.coverage_why_partial || []).length > 0 && (
                  <ul className="vs-risk__limitations">
                    {assessment.evidence_summary.coverage_why_partial.map((reason, idx) => (
                      <li key={idx}>{reason}</li>
                    ))}
                  </ul>
                )}
                <ul className="vs-risk__coverage-list">
                  {components.map((comp) => {
                    const tone = toneForCoverage(comp.coverage_state);
                    return (
                      <li key={comp.component}>
                        <span>{comp.label}</span>
                        <span className={`vs-risk__pill is-${tone}`}>
                          <CoverageIcon tone={tone} />
                          <span>{labelForCoverage(comp.coverage_state)}</span>
                        </span>
                      </li>
                    );
                  })}
                </ul>
              </section>
            </div>
          </div>

          {/* B. Four Independent Component Breakdown Cards */}
          <section className="vs-risk__section-wrap">
            <h2 className="vs-risk__section-title">Component Breakdown</h2>
            <div className="vs-risk__comp-grid">
              {components.map((comp) => {
                const tone = toneForCoverage(comp.coverage_state);
                const route = MODULE_ROUTES[comp.component] || '/dashboard';
                return (
                  <article key={comp.component} className="vs-card vs-risk__comp-card">
                    <div className="vs-risk__head-row">
                      <h3>{comp.label}</h3>
                      <span className={`vs-risk__pill is-${tone}`}>
                        <CoverageIcon tone={tone} />
                        <span>{String(comp.evidence_status || '').replaceAll('_', ' ')}</span>
                      </span>
                    </div>

                    <div className="vs-risk__comp-metrics">
                      <div>
                        <span>Component Score</span>
                        <strong>{comp.score !== null && comp.score !== undefined ? `${Number(comp.score).toFixed(1)}` : 'N/A'}</strong>
                      </div>
                      <div>
                        <span>Configured Weight</span>
                        <strong>{Math.round(Number(comp.configured_weight || 0) * 100)}%</strong>
                      </div>
                      <div>
                        <span>Effective Contribution</span>
                        <strong>
                          {comp.weighted_contribution !== null && comp.weighted_contribution !== undefined
                            ? `+${Number(comp.weighted_contribution).toFixed(1)}`
                            : 'Excluded'}
                        </strong>
                      </div>
                    </div>

                    <p className="vs-risk__explanation">{comp.explanation}</p>

                    {Array.isArray(comp.limitations) && comp.limitations.length > 0 && (
                      <ul className="vs-risk__limitations">
                        {comp.limitations.map((lim, idx) => (
                          <li key={idx}>{lim}</li>
                        ))}
                      </ul>
                    )}

                    <div className="vs-risk__comp-footer">
                      <span className="vs-risk__small-meta">{comp.finding_count || 0} finding(s)</span>
                      <Button size="sm" variant="secondary" onClick={() => navigate(route)}>
                        <span>Open Module</span>
                        <ExternalLink size={12} aria-hidden="true" />
                      </Button>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>

          {/* C. Key Findings + F. Human Officer Decision */}
          <div className="vs-risk__bottom-grid">
            <section className="vs-card vs-risk__findings-card">
              <div className="vs-risk__head-row">
                <h2>Key Risk Findings</h2>
                <span className="vs-risk__pill is-neutral">{findings.length} total</span>
              </div>

              {findings.length === 0 ? (
                <div className="vs-risk__no-findings">
                  <CheckCircle2 size={20} aria-hidden="true" />
                  <span>
                    No positive risk-contributing findings were recorded from the currently eligible modules.
                  </span>
                </div>
              ) : (
                <ul className="vs-risk__finding-list">
                  {findings.map((f) => (
                    <li key={f.id} className="vs-risk__finding-item">
                      <div className="vs-risk__head-row">
                        <div className="vs-risk__finding-title-wrap">
                          <span className={`vs-risk__pill is-${toneForSeverity(f.severity)}`}>{f.severity}</span>
                          <strong>{f.title}</strong>
                        </div>
                        <span className="vs-risk__contrib">+{Number(f.risk_contribution || 0).toFixed(1)} pts</span>
                      </div>
                      <p className="vs-risk__explanation">{f.explanation}</p>
                      <div className="vs-risk__finding-meta">
                        <span>Source: {f.source_module}</span>
                        <span>Ref: {f.evidence_reference || '—'}</span>
                        {f.source_route && (
                          <button
                            type="button"
                            className="vs-risk__link-btn"
                            onClick={() => navigate(f.source_route)}
                          >
                            Inspect source <ExternalLink size={11} aria-hidden="true" />
                          </button>
                        )}
                      </div>
                      {f.review_recommendation && (
                        <small className="vs-risk__rec-note">Recommendation: {f.review_recommendation}</small>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </section>

            {/* Human Officer Decision */}
            <section className="vs-card vs-risk__decision-card">
              <div className="vs-risk__head-row">
                <h2>Officer Decision</h2>
                <span className={`vs-risk__pill is-${decisionTone}`}>
                  {String(assessment.officer_review_decision || 'PENDING').replaceAll('_', ' ')}
                </span>
              </div>
              <p className="vs-risk__disclaimer">
                Administrative decision only — never alters the computed risk index or original OCR, forensic, or biometric outputs.
              </p>

              {assessment.reviewed_by_name && (
                <div className="vs-risk__reviewer-meta">
                  Recorded by <strong>{assessment.reviewed_by_name}</strong> ({assessment.reviewed_by_email})
                  {assessment.reviewed_at ? ` · ${new Date(assessment.reviewed_at).toLocaleString()}` : ''}
                </div>
              )}

              <label className="vs-risk__notes-label" htmlFor="vs-risk-review-notes">
                Written review notes <span className="vs-risk__req">(required)</span>
              </label>
              <textarea
                id="vs-risk-review-notes"
                rows={4}
                className="vs-risk__notes"
                placeholder="Document your rationale, corroborating checks, or escalation reason..."
                value={reviewNotes}
                onChange={(e) => {
                  setReviewNotes(e.target.value);
                  if (reviewError) setReviewError('');
                }}
              />

              {reviewError && <span className="vs-risk__err-text">{reviewError}</span>}
              {reviewMessage && <span className="vs-risk__ok-text">{reviewMessage}</span>}

              <div className="vs-risk__decision-actions">
                <Button
                  size="sm"
                  variant="primary"
                  disabled={reviewSaving || !reviewNotes.trim()}
                  onClick={() => handleReview('APPROVED')}
                >
                  Approve
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  disabled={reviewSaving || !reviewNotes.trim()}
                  onClick={() => handleReview('ESCALATED')}
                >
                  Escalate
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  disabled={reviewSaving || !reviewNotes.trim()}
                  onClick={() => handleReview('REJECTED')}
                >
                  Reject
                </Button>
              </div>
            </section>
          </div>
        </>
      ) : null}

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/face-verification')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Face Verification</span>
        </Button>
        <Button variant="primary" size="lg" onClick={() => navigate('/screening/report')}>
          <span>Continue to Screening Report</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>

      {/* Evidence Details & Version History Modal */}
      <Modal
        open={detailsOpen}
        title="Risk Assessment Evidence & Version History"
        onClose={() => setDetailsOpen(false)}
      >
        {assessment && (
          <div className="vs-risk__modal-body">
            <div>
              <h4>Weighting Limitations</h4>
              <p className="vs-risk__disclaimer">
                {assessment.evidence_summary?.weighting_limitation}
              </p>
            </div>
            <div>
              <h4>Source Record References</h4>
              <pre className="vs-risk__json">
                {JSON.stringify(assessment.source_references || {}, null, 2)}
              </pre>
            </div>
            {history.length > 0 && (
              <div>
                <h4>Assessment History ({history.length})</h4>
                <ul className="vs-risk__history-list">
                  {history.map((h) => (
                    <li key={h.id}>
                      <strong>v{h.version}</strong>
                      <span>
                        {h.risk_index !== null && h.risk_index !== undefined
                          ? `${Number(h.risk_index).toFixed(1)}/100`
                          : 'N/A'}{' '}
                        · {h.risk_classification}
                      </span>
                      <small>{new Date(h.created_at).toLocaleString()}</small>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
}
