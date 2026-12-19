import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Download,
  Eye,
  FileCheck,
  Info,
  Layers,
  MinusCircle,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import LoadingAnimation from '../../common/components/LoadingAnimation/LoadingAnimation';
import { useScreening } from '../../hooks/useScreening';
import { fetchForensicEvidenceBlobUrl } from '../../services/forensicsService';
import { downloadJson, triggerPrintPdf } from '../../common/scripts/common';
import './TamperingDetection.css';

const EVIDENCE_LABELS = {
  ela_heatmap: 'ELA Heatmap',
  integrity_heatmap: 'Noise Integrity',
  copy_move_overlay: 'Copy-Move Map',
  text_overlay: 'Text Regions',
  portrait_overlay: 'Portrait Box',
  stamp_overlay: 'Stamp / Ink',
};

const MODULE_LABELS = {
  ELA: 'Error Level Analysis (ELA)',
  METADATA: 'Metadata Inspection',
  COPY_MOVE: 'Copy-Move Detection',
  IMAGE_INTEGRITY: 'Image Integrity & Noise',
  TEXT_REGION: 'Text-Region Analysis',
  PORTRAIT: 'Portrait Localization',
  STAMP_SIGNATURE: 'Stamp & Ink Analysis',
};

function statusBannerMeta(status) {
  switch (status) {
    case 'NO_ANOMALY_DETECTED':
      return {
        cls: 'is-ok',
        Icon: CheckCircle2,
        title: 'No Significant Forensic Anomaly Detected',
        desc: 'Automated heuristic checks did not detect isolated tampering indicators. Visual officer review is still recommended.',
      };
    case 'POTENTIAL_ANOMALY':
      return {
        cls: 'is-danger',
        Icon: ShieldAlert,
        title: 'Potential Forensic Anomaly Detected — Manual Review Required',
        desc: 'One or more forensic modules detected statistical or structural inconsistencies. An anomaly is an indicator requiring review, not proof of forgery.',
      };
    case 'ANALYSIS_FAILED':
      return {
        cls: 'is-danger',
        Icon: AlertTriangle,
        title: 'Forensic Analysis Failed',
        desc: 'The forensic pipeline could not complete on this document. Retry or inspect document format integrity.',
      };
    default:
      return {
        cls: 'is-warn',
        Icon: AlertTriangle,
        title: 'Manual Review Recommended (Insufficient or Advisory Evidence)',
        desc: 'Some modules reported missing metadata, format limitations, or regions requiring visual inspection. No fabricated risk score is generated.',
      };
  }
}

export default function TamperingDetection() {
  const navigate = useNavigate();
  const { workflowData, uploadedFile, runForensicsForDocument } = useScreening();

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [activeEvidenceKey, setActiveEvidenceKey] = useState('');
  const [evidenceUrls, setEvidenceUrls] = useState({});
  const [evidenceLoading, setEvidenceLoading] = useState(false);
  const [showOverlays, setShowOverlays] = useState(true);
  const [selectedFinding, setSelectedFinding] = useState(null);

  const blobUrlsRef = useRef([]);
  const documentId = uploadedFile?.documentId || workflowData.id;
  const analysis = workflowData.forensicAnalysis;
  const findings = workflowData.forensicFindings || [];
  const summary = workflowData.forensicSummary || analysis?.summary || null;

  const availableEvidenceKeys = useMemo(() => {
    const keys = Object.keys(analysis?.evidence_urls || {});
    return keys.filter((k) => EVIDENCE_LABELS[k]);
  }, [analysis]);

  const executeForensics = useCallback(
    async ({ force = false } = {}) => {
      if (!documentId) return;
      try {
        setLoading(true);
        setErrorMsg('');
        await runForensicsForDocument(documentId, { force });
      } catch (err) {
        setErrorMsg(err?.message || 'Forensic tampering analysis could not be completed.');
      } finally {
        setLoading(false);
      }
    },
    [documentId, runForensicsForDocument]
  );

  useEffect(() => {
    if (documentId && !analysis) {
      executeForensics({ force: false });
    }
  }, [documentId, analysis, executeForensics]);

  useEffect(() => {
    if (availableEvidenceKeys.length > 0 && !availableEvidenceKeys.includes(activeEvidenceKey)) {
      const preferred = availableEvidenceKeys.includes('ela_heatmap')
        ? 'ela_heatmap'
        : availableEvidenceKeys[0];
      setActiveEvidenceKey(preferred);
    }
  }, [availableEvidenceKeys, activeEvidenceKey]);

  // Revoke object URLs whenever analysis changes or component unmounts
  useEffect(() => {
    return () => {
      blobUrlsRef.current.forEach((url) => URL.revokeObjectURL(url));
      blobUrlsRef.current = [];
    };
  }, []);

  // Load selected private evidence image via JWT-authenticated Axios request
  useEffect(() => {
    if (!analysis?.id || !activeEvidenceKey) return;
    const cacheKey = `${analysis.id}:${activeEvidenceKey}`;
    if (evidenceUrls[cacheKey]) return;

    let cancelled = false;
    (async () => {
      try {
        setEvidenceLoading(true);
        const blobUrl = await fetchForensicEvidenceBlobUrl(analysis.id, activeEvidenceKey);
        if (cancelled) {
          URL.revokeObjectURL(blobUrl);
          return;
        }
        blobUrlsRef.current.push(blobUrl);
        setEvidenceUrls((prev) => ({ ...prev, [cacheKey]: blobUrl }));
      } catch {
        // Leave missing cleanly without inventing fallback imagery
      } finally {
        if (!cancelled) setEvidenceLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [analysis?.id, activeEvidenceKey, evidenceUrls]);

  const activeEvidenceUrl =
    analysis?.id && activeEvidenceKey ? evidenceUrls[`${analysis.id}:${activeEvidenceKey}`] : '';

  const overlayBoxes = useMemo(() => {
    if (!showOverlays) return [];
    return findings
      .filter((f) => f.bounding_box && typeof f.bounding_box.nx1 === 'number')
      .map((f) => ({
        id: f.id,
        label: f.bounding_box.label || MODULE_LABELS[f.detection_type] || f.detection_type,
        status: f.status,
        box: f.bounding_box,
      }));
  }, [findings, showOverlays]);

  const banner = statusBannerMeta(analysis?.status);
  const BannerIcon = banner.Icon;

  if (!documentId) {
    return (
      <DashboardLayout
        title="Tampering"
        accentTitle="Detection"
        subtitle="Forensic ELA, metadata inspection, copy-move detection, and region integrity analysis."
        breadcrumbs={[
          { label: 'Workspace', path: '/dashboard' },
          { label: 'Screening', path: '/screening/new' },
          { label: 'Tampering Detection' },
        ]}
        bannerIcon={Layers}
      >
        <ScreeningStepper currentStep={5} />
        <section className="vs-card vs-tamper__empty">
          <h2>No Document Staged for Forensic Analysis</h2>
          <p>Upload an identity document first to run Error Level Analysis and image integrity checks.</p>
          <Button variant="primary" onClick={() => navigate('/screening/new')}>
            <span>Go to New Screening</span>
          </Button>
        </section>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout
      title="Tampering"
      accentTitle="Detection"
      subtitle="Forensic ELA, metadata inspection, copy-move detection, and region integrity analysis."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Tampering Detection' },
      ]}
      bannerIcon={Layers}
      headerActions={
        <>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => executeForensics({ force: true })}
            disabled={loading}
          >
            <RefreshCw size={14} aria-hidden="true" />
            <span>{loading ? 'Analyzing...' : 'Re-run Forensics'}</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() =>
              downloadJson(
                { analysis, findings, summary },
                `${workflowData.caseId || 'document'}-forensics.json`
              )
            }
            disabled={!analysis}
          >
            <Download size={14} aria-hidden="true" />
            <span>Export JSON</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={triggerPrintPdf}>
            <FileCheck size={14} aria-hidden="true" />
            <span>Download PDF</span>
          </Button>
        </>
      }
    >
      <ScreeningStepper currentStep={5} />

      {loading ? (
        <section className="vs-card vs-tamper__loading">
          <LoadingAnimation label="Running ELA, metadata, ORB copy-move, noise integrity, and region forensics..." />
        </section>
      ) : errorMsg ? (
        <section className="vs-card vs-tamper__error-card">
          <div className="vs-auth-alert is-error" role="alert">
            {errorMsg}
          </div>
          <Button variant="primary" onClick={() => executeForensics({ force: true })}>
            <RefreshCw size={15} aria-hidden="true" />
            <span>Retry Forensic Analysis</span>
          </Button>
        </section>
      ) : (
        <>
          {analysis && (
            <div className={`vs-status-banner ${banner.cls} vs-tamper__banner`}>
              <BannerIcon size={20} aria-hidden="true" />
              <div className="vs-tamper__banner-body">
                <strong>
                  {banner.title}
                  {analysis.duration_ms != null ? ` · ${analysis.duration_ms} ms` : ''}
                </strong>
                <p>{banner.desc}</p>
                {summary && (
                  <div className="vs-tamper__summary-chips">
                    <span className="vs-tamper__chip is-ok">
                      No anomaly: {summary.no_anomaly_detected ?? 0}
                    </span>
                    <span className="vs-tamper__chip is-danger">
                      Potential anomaly: {summary.potential_anomaly ?? 0}
                    </span>
                    <span className="vs-tamper__chip is-warn">
                      Review: {summary.needs_review ?? 0}
                    </span>
                    <span className="vs-tamper__chip">
                      N/A: {summary.not_applicable ?? 0}
                    </span>
                    <span className="vs-tamper__chip">
                      Engine: {analysis.engine_version} (v{analysis.version})
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}

          <div className="vs-tamper__grid">
            {/* Left Dual Forensic Viewer */}
            <section className="vs-card vs-card--glow-blue vs-tamper__compare-card">
              <div className="vs-card-head">
                <div className="vs-card-head__title">
                  <Layers size={18} aria-hidden="true" />
                  <h2>Forensic evidence viewer</h2>
                </div>
                <label className="vs-tamper__toggle">
                  <input
                    type="checkbox"
                    checked={showOverlays}
                    onChange={(e) => setShowOverlays(e.target.checked)}
                  />
                  <span>Region overlays</span>
                </label>
              </div>

              {availableEvidenceKeys.length > 0 && (
                <div className="vs-tamper__tabs" role="tablist" aria-label="Forensic evidence layers">
                  {availableEvidenceKeys.map((key) => (
                    <button
                      key={key}
                      type="button"
                      role="tab"
                      aria-selected={activeEvidenceKey === key}
                      className={`vs-tamper__tab ${activeEvidenceKey === key ? 'is-active' : ''}`}
                      onClick={() => setActiveEvidenceKey(key)}
                    >
                      {EVIDENCE_LABELS[key] || key}
                    </button>
                  ))}
                </div>
              )}

              <div className="vs-tamper__dual">
                <div className="vs-tamper__pane">
                  <span className="vs-tamper__pane-tag">Original document</span>
                  {uploadedFile?.isImage && uploadedFile?.previewUrl ? (
                    <div className="vs-tamper__img-wrap">
                      <img
                        src={uploadedFile.previewUrl}
                        alt={uploadedFile.name || 'Original uploaded document'}
                        className="vs-tamper__img"
                      />
                      {overlayBoxes.map((item) => (
                        <div
                          key={item.id}
                          className={`vs-tamper__bbox ${
                            item.status === 'POTENTIAL_ANOMALY' ? 'is-danger' : 'is-warn'
                          }`}
                          style={{
                            left: `${item.box.nx1 * 100}%`,
                            top: `${item.box.ny1 * 100}%`,
                            width: `${Math.max(1, (item.box.nx2 - item.box.nx1) * 100)}%`,
                            height: `${Math.max(1, (item.box.ny2 - item.box.ny1) * 100)}%`,
                          }}
                          title={item.label}
                        />
                      ))}
                    </div>
                  ) : (
                    <div className="vs-tamper__placeholder">
                      <Info size={18} aria-hidden="true" />
                      <span>
                        {uploadedFile?.isPdf
                          ? 'PDF container inspected on page 1. View generated forensic overlays on the right.'
                          : 'Original preview unavailable for this session.'}
                      </span>
                    </div>
                  )}
                </div>

                <div className="vs-tamper__pane">
                  <span className="vs-tamper__pane-tag">
                    {EVIDENCE_LABELS[activeEvidenceKey] || 'Evidence artifact'}
                  </span>
                  {evidenceLoading ? (
                    <div className="vs-tamper__placeholder">
                      <span>Loading private evidence image...</span>
                    </div>
                  ) : activeEvidenceUrl ? (
                    <div className="vs-tamper__heat-row">
                      <div className="vs-tamper__img-wrap">
                        <img
                          src={activeEvidenceUrl}
                          alt={EVIDENCE_LABELS[activeEvidenceKey] || 'Forensic evidence visualization'}
                          className="vs-tamper__img"
                        />
                      </div>
                      {activeEvidenceKey === 'ela_heatmap' && (
                        <div className="vs-tamper__spectrum" aria-hidden="true">
                          <span>Hi</span>
                          <div className="bar" />
                          <span>Lo</span>
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="vs-tamper__placeholder">
                      <MinusCircle size={18} aria-hidden="true" />
                      <span>
                        No image artifact generated for this layer (e.g., ELA is JPEG-only).
                      </span>
                    </div>
                  )}
                </div>
              </div>

              <p className="vs-tamper__disclaimer">
                Note: Original files are never overwritten. Evidence visualizations are streamed privately to the authenticated document owner.
              </p>
            </section>

            {/* Right Module Findings */}
            <section className="vs-card vs-card--glow-purple vs-tamper__findings-card">
              <div className="vs-card-head__title">
                <ShieldAlert size={18} aria-hidden="true" />
                <h2>Forensic module findings ({findings.length})</h2>
              </div>

              <div className="vs-tamper__list">
                {findings.length === 0 ? (
                  <p className="vs-tamper__empty-note">No forensic findings recorded yet.</p>
                ) : (
                  findings.map((finding) => (
                    <article key={finding.id} className="vs-tamper__mod-card">
                      <div className="vs-tamper__mod-top">
                        <strong>{MODULE_LABELS[finding.detection_type] || finding.detection_type}</strong>
                        <RiskBadge level={finding.status} label={finding.status.replaceAll('_', ' ')} />
                      </div>
                      <h3 className="vs-tamper__mod-title">{finding.title}</h3>
                      <p>{finding.description}</p>
                      <div className="vs-tamper__mod-foot">
                        <span className="vs-tamper__sev">Severity: {finding.severity}</span>
                        {finding.confidence !== null && finding.confidence !== undefined && (
                          <span className="vs-tamper__conf-val">{Number(finding.confidence).toFixed(1)}%</span>
                        )}
                        <button
                          type="button"
                          className="vs-tamper__ev-btn"
                          onClick={() => {
                            if (finding.evidence_reference && availableEvidenceKeys.includes(finding.evidence_reference)) {
                              setActiveEvidenceKey(finding.evidence_reference);
                            }
                            setSelectedFinding(finding);
                          }}
                        >
                          <Eye size={13} aria-hidden="true" />
                          <span>Inspect evidence</span>
                        </button>
                      </div>
                    </article>
                  ))
                )}
              </div>
            </section>
          </div>
        </>
      )}

      <Modal
        open={Boolean(selectedFinding)}
        onClose={() => setSelectedFinding(null)}
        title={selectedFinding?.title || 'Forensic Finding Details'}
      >
        {selectedFinding && (
          <div className="vs-tamper-modal">
            <div className="vs-tamper-modal__row">
              <RiskBadge
                level={selectedFinding.status}
                label={selectedFinding.status.replaceAll('_', ' ')}
              />
              <span className="vs-tamper__sev">
                Module: <strong>{selectedFinding.detection_type}</strong> · Severity:{' '}
                <strong>{selectedFinding.severity}</strong>
              </span>
            </div>
            <p className="vs-tamper-modal__desc">{selectedFinding.description}</p>
            {selectedFinding.algorithm_output && Object.keys(selectedFinding.algorithm_output).length > 0 && (
              <pre className="vs-tamper-modal__json">
                {JSON.stringify(selectedFinding.algorithm_output, null, 2)}
              </pre>
            )}
            <div className="vs-tamper-modal__note">
              A forensic anomaly indicates statistical or structural variance requiring human verification. It is never standalone proof of forgery. Face identity matching is performed in Phase 5.
            </div>
          </div>
        )}
      </Modal>

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/validation')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Validation</span>
        </Button>
        <Button variant="primary" size="lg" onClick={() => navigate('/screening/face-verification')}>
          <span>Continue to Face Verification</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>
    </DashboardLayout>
  );
}
