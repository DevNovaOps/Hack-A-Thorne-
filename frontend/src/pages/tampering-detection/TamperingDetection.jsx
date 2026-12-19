import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Database,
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

const EVIDENCE_TAB_ORDER = [
  'ela_heatmap',
  'integrity_heatmap',
  'copy_move_overlay',
  'text_overlay',
  'portrait_overlay',
  'stamp_overlay',
  'metadata_panel',
];

const EVIDENCE_LABELS = {
  ela_heatmap: 'ELA Heatmap',
  integrity_heatmap: 'Noise Integrity',
  copy_move_overlay: 'Copy-Move Map',
  text_overlay: 'Text Regions',
  portrait_overlay: 'Portrait Box',
  stamp_overlay: 'Stamp / Ink',
  metadata_panel: 'Metadata',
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

const DETECTION_TO_DEFAULT_KEY = {
  ELA: 'ela_heatmap',
  IMAGE_INTEGRITY: 'integrity_heatmap',
  COPY_MOVE: 'copy_move_overlay',
  TEXT_REGION: 'text_overlay',
  PORTRAIT: 'portrait_overlay',
  STAMP_SIGNATURE: 'stamp_overlay',
  METADATA: 'metadata_panel',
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

function formatEvidenceError(err) {
  const httpStatus = err?.status || err?.response?.status;
  if (httpStatus === 401) return 'Session expired (401). Please sign in again to view private forensic evidence.';
  if (httpStatus === 403) return 'Access denied (403). You do not have permission to view this evidence artifact.';
  if (httpStatus === 404) return 'Evidence image not found (404) for this analysis run.';
  return err?.message || 'Unable to load private forensic evidence image from the server.';
}

function renderValue(val) {
  if (val === null || val === undefined || val === '') return '—';
  if (typeof val === 'boolean') return val ? 'Yes' : 'No';
  if (typeof val === 'object') return JSON.stringify(val);
  return String(val);
}

function MetadataPanel({ finding }) {
  const data = finding?.algorithm_output || {};
  const primaryRows = [
    ['Metadata Status', data.metadata_status || 'UNKNOWN'],
    ['Format / MIME', [data.format, data.mime_type].filter(Boolean).join(' · ') || '—'],
    [
      'Dimensions',
      data.dimensions ? `${data.dimensions.width} × ${data.dimensions.height} px` : '—',
    ],
    ['Color Mode / ICC', [data.mode, data.has_icc_profile != null ? `ICC: ${data.has_icc_profile ? 'Yes' : 'No'}` : ''].filter(Boolean).join(' · ') || '—'],
    ['Software / Creator', data.software || [data.creator, data.producer].filter(Boolean).join(' | ') || 'Not present'],
    ['Created Timestamp', data.created_timestamp || 'Not present'],
    ['Modified Timestamp', data.modified_timestamp || 'Not present'],
    ['EXIF Tags / Container', data.exif_tag_count != null ? `${data.exif_tag_count} EXIF / ${data.info_tag_count ?? 0} info` : '—'],
    ['PDF Revisions (%%EOF)', data.eof_marker_count != null ? String(data.eof_marker_count) : 'N/A'],
    ['ExifTool Used', data.exiftool_used ? 'Yes' : 'No (Pillow / PyMuPDF fallback)'],
  ];
  const exifEntries = Object.entries(data.exif_fields || {});

  return (
    <div className="vs-tamper-meta" data-testid="metadata-inspection-panel">
      <div className="vs-tamper-meta__head">
        <Database size={15} aria-hidden="true" />
        <strong>Structured Metadata Inspection (No image artifact generated)</strong>
      </div>
      <dl className="vs-tamper-meta__grid">
        {primaryRows.map(([label, value]) => (
          <div key={label} className="vs-tamper-meta__row">
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      {exifEntries.length > 0 && (
        <div className="vs-tamper-meta__sub">
          <h4>Embedded EXIF Fields</h4>
          <dl className="vs-tamper-meta__grid">
            {exifEntries.map(([k, v]) => (
              <div key={k} className="vs-tamper-meta__row">
                <dt>{k}</dt>
                <dd>{renderValue(v)}</dd>
              </div>
            ))}
          </dl>
        </div>
      )}
    </div>
  );
}

export default function TamperingDetection() {
  const navigate = useNavigate();
  const { workflowData, uploadedFile, runForensicsForDocument } = useScreening();

  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [activeEvidenceKey, setActiveEvidenceKey] = useState('');
  const [evidenceUrls, setEvidenceUrls] = useState({});
  const [evidenceErrors, setEvidenceErrors] = useState({});
  const [evidenceLoadingKey, setEvidenceLoadingKey] = useState('');
  const [showOverlays, setShowOverlays] = useState(true);
  const [selectedFinding, setSelectedFinding] = useState(null);

  const blobRegistryRef = useRef(new Map());
  const inFlightKeysRef = useRef(new Set());
  const activeAnalysisIdRef = useRef(null);

  const documentId = uploadedFile?.documentId || workflowData.id;
  const analysis =
    workflowData.forensicAnalysis &&
    (!documentId || workflowData.forensicAnalysis.document_id === documentId)
      ? workflowData.forensicAnalysis
      : null;
  const findings = useMemo(
    () => (analysis ? workflowData.forensicFindings || analysis.findings || [] : []),
    [analysis, workflowData.forensicFindings]
  );
  const summary = analysis ? workflowData.forensicSummary || analysis.summary || null : null;

  const metadataFinding = useMemo(
    () => findings.find((f) => f.detection_type === 'METADATA') || null,
    [findings]
  );

  const availableImageKeys = useMemo(() => {
    const rawKeys = Object.keys(analysis?.evidence_urls || {});
    return rawKeys.filter((k) => Boolean(EVIDENCE_LABELS[k]));
  }, [analysis]);

  const allTabKeys = useMemo(() => {
    const set = new Set(availableImageKeys);
    if (metadataFinding) set.add('metadata_panel');
    return EVIDENCE_TAB_ORDER.filter((k) => set.has(k));
  }, [availableImageKeys, metadataFinding]);

  // Revoke only stale blobs when switching to a different analysis or document
  const revokeAllBlobs = useCallback(() => {
    blobRegistryRef.current.forEach((url) => URL.revokeObjectURL(url));
    blobRegistryRef.current.clear();
    inFlightKeysRef.current.clear();
  }, []);

  useEffect(() => {
    const nextAnalysisId = analysis?.id || null;
    if (activeAnalysisIdRef.current && activeAnalysisIdRef.current !== nextAnalysisId) {
      revokeAllBlobs();
      setEvidenceUrls({});
      setEvidenceErrors({});
      setEvidenceLoadingKey('');
      setActiveEvidenceKey('');
      setSelectedFinding(null);
    }
    activeAnalysisIdRef.current = nextAnalysisId;
  }, [analysis?.id, revokeAllBlobs]);

  useEffect(() => {
    return () => {
      revokeAllBlobs();
    };
  }, [revokeAllBlobs]);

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
    if (allTabKeys.length > 0 && !allTabKeys.includes(activeEvidenceKey)) {
      const preferred = allTabKeys.includes('ela_heatmap') ? 'ela_heatmap' : allTabKeys[0];
      setActiveEvidenceKey(preferred);
    }
  }, [allTabKeys, activeEvidenceKey]);

  const loadEvidenceKey = useCallback(
    async (targetAnalysisId, key) => {
      if (!targetAnalysisId || !key || key === 'metadata_panel') return;
      if (!availableImageKeys.includes(key)) return;
      const cacheKey = `${targetAnalysisId}:${key}`;
      if (blobRegistryRef.current.has(cacheKey) || inFlightKeysRef.current.has(cacheKey)) {
        return;
      }

      inFlightKeysRef.current.add(cacheKey);
      setEvidenceLoadingKey(cacheKey);
      setEvidenceErrors((prev) => {
        if (!prev[cacheKey]) return prev;
        const copy = { ...prev };
        delete copy[cacheKey];
        return copy;
      });

      try {
        const blobUrl = await fetchForensicEvidenceBlobUrl(targetAnalysisId, key);
        // Guard against stale async completion after user switched documents/analyses
        if (activeAnalysisIdRef.current !== targetAnalysisId) {
          URL.revokeObjectURL(blobUrl);
          return;
        }
        blobRegistryRef.current.set(cacheKey, blobUrl);
        setEvidenceUrls((prev) => ({ ...prev, [cacheKey]: blobUrl }));
      } catch (err) {
        if (activeAnalysisIdRef.current === targetAnalysisId) {
          setEvidenceErrors((prev) => ({ ...prev, [cacheKey]: formatEvidenceError(err) }));
        }
      } finally {
        inFlightKeysRef.current.delete(cacheKey);
        setEvidenceLoadingKey((curr) => (curr === cacheKey ? '' : curr));
      }
    },
    [availableImageKeys]
  );

  useEffect(() => {
    if (analysis?.id && activeEvidenceKey && activeEvidenceKey !== 'metadata_panel') {
      loadEvidenceKey(analysis.id, activeEvidenceKey);
    }
  }, [analysis?.id, activeEvidenceKey, loadEvidenceKey]);

  const handleInspectFinding = useCallback(
    (finding) => {
      if (!finding) return;
      const mappedKey =
        finding.detection_type === 'METADATA'
          ? 'metadata_panel'
          : finding.evidence_reference && availableImageKeys.includes(finding.evidence_reference)
            ? finding.evidence_reference
            : DETECTION_TO_DEFAULT_KEY[finding.detection_type] || '';

      if (mappedKey === 'metadata_panel' || availableImageKeys.includes(mappedKey)) {
        setActiveEvidenceKey(mappedKey);
        if (analysis?.id && mappedKey !== 'metadata_panel') {
          loadEvidenceKey(analysis.id, mappedKey);
        }
      }
      setSelectedFinding(finding);
    },
    [analysis?.id, availableImageKeys, loadEvidenceKey]
  );

  const activeCacheKey =
    analysis?.id && activeEvidenceKey && activeEvidenceKey !== 'metadata_panel'
      ? `${analysis.id}:${activeEvidenceKey}`
      : '';
  const activeEvidenceUrl = activeCacheKey ? evidenceUrls[activeCacheKey] || '' : '';
  const activeEvidenceError = activeCacheKey ? evidenceErrors[activeCacheKey] || '' : '';
  const isActiveEvidenceLoading = Boolean(activeCacheKey && evidenceLoadingKey === activeCacheKey);

  const selectedModalImageKey =
    selectedFinding &&
    selectedFinding.detection_type !== 'METADATA' &&
    selectedFinding.evidence_reference &&
    availableImageKeys.includes(selectedFinding.evidence_reference)
      ? selectedFinding.evidence_reference
      : '';
  const selectedModalImageUrl =
    analysis?.id && selectedModalImageKey
      ? evidenceUrls[`${analysis.id}:${selectedModalImageKey}`] || ''
      : '';
  const selectedModalImageError =
    analysis?.id && selectedModalImageKey
      ? evidenceErrors[`${analysis.id}:${selectedModalImageKey}`] || ''
      : '';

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

          <div className="vs-tamper__grid" data-testid="forensics-workspace-grid">
            {/* Left Sticky Forensic Evidence Viewer */}
            <section
              className="vs-card vs-card--glow-blue vs-tamper__compare-card"
              data-testid="forensic-evidence-viewer"
            >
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

              {allTabKeys.length > 0 && (
                <div className="vs-tamper__tabs" role="tablist" aria-label="Forensic evidence layers">
                  {allTabKeys.map((key) => (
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

              {activeEvidenceKey === 'metadata_panel' ? (
                <MetadataPanel finding={metadataFinding} />
              ) : (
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
                    {isActiveEvidenceLoading ? (
                      <div className="vs-tamper__placeholder">
                        <span>Loading private evidence image...</span>
                      </div>
                    ) : activeEvidenceError ? (
                      <div className="vs-tamper__placeholder is-error" role="alert">
                        <AlertTriangle size={18} aria-hidden="true" />
                        <span>{activeEvidenceError}</span>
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
                          No image artifact generated for this layer (e.g., ELA is JPEG-only, or no clone cluster was detected).
                        </span>
                      </div>
                    )}
                  </div>
                </div>
              )}

              <p className="vs-tamper__disclaimer">
                Note: Original files are never overwritten. Evidence visualizations are streamed privately to the authenticated document owner.
              </p>
            </section>

            {/* Right Independently Scrollable Module Findings Panel */}
            <section
              className="vs-card vs-card--glow-purple vs-tamper__findings-card"
              data-testid="forensic-findings-panel"
            >
              <div className="vs-tamper__findings-head">
                <div className="vs-card-head__title">
                  <ShieldAlert size={18} aria-hidden="true" />
                  <h2>Forensic module findings ({findings.length})</h2>
                </div>
                <span className="vs-tamper__scroll-hint">Scroll to inspect all 7 modules</span>
              </div>

              <div className="vs-tamper__list" data-testid="forensic-findings-list">
                {findings.length === 0 ? (
                  <p className="vs-tamper__empty-note">No forensic findings recorded yet.</p>
                ) : (
                  findings.map((finding) => (
                    <article
                      key={finding.id}
                      className={`vs-tamper__mod-card ${
                        selectedFinding?.id === finding.id ? 'is-selected' : ''
                      }`}
                    >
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
                          data-testid={`inspect-evidence-${finding.detection_type}`}
                          onClick={() => handleInspectFinding(finding)}
                        >
                          <Eye size={13} aria-hidden="true" />
                          <span>
                            {finding.detection_type === 'METADATA' ? 'Inspect metadata' : 'Inspect evidence'}
                          </span>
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
        isOpen={Boolean(selectedFinding)}
        onClose={() => setSelectedFinding(null)}
        title={selectedFinding?.title || 'Forensic Finding Details'}
        maxWidth="760px"
      >
        {selectedFinding && (
          <div className="vs-tamper-modal" data-testid="forensic-evidence-modal">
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

            {selectedFinding.detection_type === 'METADATA' ? (
              <MetadataPanel finding={selectedFinding} />
            ) : selectedModalImageKey ? (
              selectedModalImageError ? (
                <div className="vs-tamper__placeholder is-error" role="alert">
                  <AlertTriangle size={18} aria-hidden="true" />
                  <span>{selectedModalImageError}</span>
                </div>
              ) : selectedModalImageUrl ? (
                <div className="vs-tamper-modal__img-wrap">
                  <img
                    src={selectedModalImageUrl}
                    alt={`${MODULE_LABELS[selectedFinding.detection_type] || selectedFinding.detection_type} evidence`}
                    className="vs-tamper__img"
                  />
                </div>
              ) : (
                <div className="vs-tamper__placeholder">
                  <span>Loading private evidence image...</span>
                </div>
              )
            ) : (
              <div className="vs-tamper__placeholder">
                <MinusCircle size={18} aria-hidden="true" />
                <span>
                  No visual evidence artifact was generated for this finding. Review the structured algorithm output below.
                </span>
              </div>
            )}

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
