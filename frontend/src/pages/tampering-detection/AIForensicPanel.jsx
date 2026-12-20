import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertTriangle, Cpu, Eye, MinusCircle, RefreshCw, Sparkles } from 'lucide-react';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import {
  fetchAIEvidenceBlobUrl,
  fetchDocumentAIForensicResults,
  runAIForensicAnalysis,
} from '../../services/forensicsService';

function formatAIError(err, actionLabel) {
  const status = err?.response?.status;
  const backendMsg = err?.response?.data?.message || err?.message;
  if (status === 401) return `Authentication required (401) for ${actionLabel}. Please sign in again.`;
  if (status === 403) return `Access denied (403) for ${actionLabel}.`;
  if (status === 404) return `Artifact unavailable (404) for ${actionLabel}.`;
  if (status === 503) return backendMsg || 'Selected AI model is currently unavailable (503).';
  if (status === 422) return backendMsg || `Unable to process ${actionLabel} (422).`;
  if (status >= 500) return `Server error (${status}) during ${actionLabel}.`;
  return backendMsg || `Unable to load ${actionLabel}.`;
}

export default function AIForensicPanel({
  documentId,
  currentPage,
  effectivePageCount,
  isPdf,
  activeOrigUrl,
  onSelectPage,
}) {
  const [selectedModel, setSelectedModel] = useState('trufor');
  const [modelsInfo, setModelsInfo] = useState([]);
  const [deviceInfo, setDeviceInfo] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [analyzedPages, setAnalyzedPages] = useState([]);
  const [pageSummaries, setPageSummaries] = useState({});
  const [runningPages, setRunningPages] = useState([]);
  const [fetching, setFetching] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [locUrl, setLocUrl] = useState('');
  const [relUrl, setRelUrl] = useState('');
  const [evidenceError, setEvidenceError] = useState('');
  const [showRegions, setShowRegions] = useState(true);
  const [inspectModal, setInspectModal] = useState(null); // null | 'localization' | 'reliability'

  const reqSeqRef = useRef(0);
  const currentPageRef = useRef(currentPage);
  const blobRef = useRef({ loc: '', rel: '' });

  useEffect(() => {
    currentPageRef.current = currentPage;
  }, [currentPage]);

  const loading = runningPages.length > 0;
  const isCurrentPageRunning = runningPages.includes(currentPage);

  const revokeAll = useCallback(() => {
    if (blobRef.current.loc) URL.revokeObjectURL(blobRef.current.loc);
    if (blobRef.current.rel) URL.revokeObjectURL(blobRef.current.rel);
    blobRef.current = { loc: '', rel: '' };
  }, []);

  useEffect(() => () => revokeAll(), [revokeAll]);

  const loadPersisted = useCallback(async () => {
    if (!documentId) return;
    const seq = ++reqSeqRef.current;
    setFetching(true);
    setErrorMsg('');
    try {
      const data = await fetchDocumentAIForensicResults(documentId, {
        page: currentPage,
        model: selectedModel,
      });
      if (reqSeqRef.current !== seq) return;
      setAnalysis(data?.analysis || null);
      setModelsInfo(Array.isArray(data?.models) ? data.models : []);
      setDeviceInfo(data?.device_info || null);
      setAnalyzedPages(Array.isArray(data?.analyzed_pages) ? data.analyzed_pages : []);
      if (Array.isArray(data?.analyses)) {
        const latestByPage = {};
        data.analyses.forEach((item) => {
          if (item?.page_num && !latestByPage[item.page_num]) {
            latestByPage[item.page_num] = item;
          }
        });
        setPageSummaries(latestByPage);
      }
    } catch (err) {
      if (reqSeqRef.current !== seq) return;
      setAnalysis(null);
      setErrorMsg(formatAIError(err, 'AI forensic results'));
    } finally {
      if (reqSeqRef.current === seq) setFetching(false);
    }
  }, [documentId, currentPage, selectedModel]);

  useEffect(() => {
    loadPersisted();
  }, [loadPersisted]);

  // Load private localization + reliability heatmaps whenever active completed analysis changes
  useEffect(() => {
    let cancelled = false;
    revokeAll();
    setLocUrl('');
    setRelUrl('');
    setEvidenceError('');

    if (!analysis?.id || analysis.status !== 'COMPLETED') {
      return undefined;
    }

    (async () => {
      try {
        const urls = analysis.evidence_urls || {};
        if (urls.localization) {
          const lUrl = await fetchAIEvidenceBlobUrl(analysis.id, 'localization');
          if (cancelled) {
            URL.revokeObjectURL(lUrl);
            return;
          }
          blobRef.current.loc = lUrl;
          setLocUrl(lUrl);
        }
        if (urls.reliability) {
          const rUrl = await fetchAIEvidenceBlobUrl(analysis.id, 'reliability');
          if (cancelled) {
            URL.revokeObjectURL(rUrl);
            return;
          }
          blobRef.current.rel = rUrl;
          setRelUrl(rUrl);
        }
      } catch (err) {
        if (!cancelled) {
          setEvidenceError(formatAIError(err, 'AI evidence heatmaps'));
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [analysis?.id, analysis?.status, analysis?.evidence_urls, revokeAll]);

  const handleRunAI = useCallback(async () => {
    if (!documentId) return;
    const targetPage = currentPage;
    setRunningPages((prev) => (prev.includes(targetPage) ? prev : [...prev, targetPage]));
    setErrorMsg('');
    try {
      const data = await runAIForensicAnalysis(documentId, {
        page: targetPage,
        model: selectedModel,
      });
      const resultAnalysis = data?.analysis || null;
      if (resultAnalysis) {
        setPageSummaries((prev) => ({ ...prev, [targetPage]: resultAnalysis }));
      }
      if (currentPageRef.current === targetPage) {
        setAnalysis(resultAnalysis);
      }
      setAnalyzedPages((prev) =>
        Array.from(new Set([...prev, targetPage])).sort((a, b) => a - b)
      );
    } catch (err) {
      const errAnalysis = err?.response?.data?.errors?.analysis || null;
      if (errAnalysis) {
        setPageSummaries((prev) => ({ ...prev, [targetPage]: errAnalysis }));
        if (currentPageRef.current === targetPage) setAnalysis(errAnalysis);
      }
      setErrorMsg(formatAIError(err, `${selectedModel} AI analysis (page ${targetPage})`));
    } finally {
      setRunningPages((prev) => prev.filter((p) => p !== targetPage));
    }
  }, [documentId, currentPage, selectedModel]);

  const handleRunAllAI = useCallback(async () => {
    if (!documentId) return;
    const allPages = Array.from({ length: Math.max(1, effectivePageCount) }, (_, i) => i + 1);
    setRunningPages(allPages);
    setErrorMsg('');
    try {
      const data = await runAIForensicAnalysis(documentId, {
        page: currentPage,
        runAll: true,
        model: selectedModel,
      });
      const list = Array.isArray(data?.analyses) ? data.analyses : [];
      if (list.length > 0) {
        setPageSummaries((prev) => {
          const next = { ...prev };
          list.forEach((item) => {
            if (item?.page_num) next[item.page_num] = item;
          });
          return next;
        });
        const activeMatch =
          list.find((item) => item.page_num === currentPageRef.current) || data?.analysis || list[0];
        if (activeMatch) setAnalysis(activeMatch);
      } else if (data?.analysis) {
        setAnalysis(data.analysis);
      }
      const donePages = Array.isArray(data?.analyzed_pages) ? data.analyzed_pages : [];
      if (donePages.length > 0) {
        setAnalyzedPages((prev) =>
          Array.from(new Set([...prev, ...donePages])).sort((a, b) => a - b)
        );
      }
      const failed = Array.isArray(data?.failed_pages) ? data.failed_pages : [];
      if (failed.length > 0) {
        setErrorMsg(
          `Completed ${donePages.length}/${allPages.length} pages. Failed: ${failed
            .map((f) => `P${f.page} (${f.status})`)
            .join(', ')}.`
        );
      }
    } catch (err) {
      const list = err?.response?.data?.errors?.analyses;
      if (Array.isArray(list) && list.length > 0) {
        setPageSummaries((prev) => {
          const next = { ...prev };
          list.forEach((item) => {
            if (item?.page_num) next[item.page_num] = item;
          });
          return next;
        });
        const activeMatch = list.find((item) => item.page_num === currentPageRef.current) || list[0];
        if (activeMatch) setAnalysis(activeMatch);
      }
      setErrorMsg(formatAIError(err, `${selectedModel} AI analysis (all ${effectivePageCount} pages)`));
    } finally {
      setRunningPages([]);
    }
  }, [documentId, currentPage, effectivePageCount, selectedModel]);

  const activeModelMeta = modelsInfo.find((m) => m.name === selectedModel) || null;
  const regions = Array.isArray(analysis?.regions) ? analysis.regions : [];
  const rawMeta = analysis?.raw_metadata || {};
  const physicalDamage = rawMeta.physical_damage || null;
  const modelReliability = rawMeta.model_reliability || null;
  const reviewRec = rawMeta.manual_review_recommendation || null;
  const qualityLimits = Array.isArray(physicalDamage?.image_quality_limitations)
    ? physicalDamage.image_quality_limitations
    : [];
  const damageObs = Array.isArray(physicalDamage?.observations)
    ? physicalDamage.observations
    : [];
  const regionAssessments = Array.isArray(physicalDamage?.region_assessments)
    ? physicalDamage.region_assessments
    : [];
  const reliabilityLimits = Array.isArray(rawMeta.reliability_limitations)
    ? rawMeta.reliability_limitations
    : [];
  const interpretationNotice = Array.isArray(rawMeta.interpretation_notice)
    ? rawMeta.interpretation_notice
    : [
        'Highlighted regions are model attention/evidence outputs, not confirmed forgeries.',
        'A highlighted portrait does NOT prove portrait replacement.',
        'Raw TruFor model score is NOT a calibrated fraud probability.',
        'Physical damage, compression, and glare can influence model output.',
        'Final decisions always require human officer review.',
      ];

  const statusBadgeLevel =
    analysis?.status === 'MODEL_UNAVAILABLE' || analysis?.status === 'UNSUPPORTED_FORMAT'
      ? 'NEEDS_REVIEW'
      : analysis?.status === 'ANALYSIS_FAILED'
        ? 'ANALYSIS_FAILED'
        : analysis?.assessment || 'NEEDS_REVIEW';

  const statusBadgeLabel =
    analysis?.status === 'COMPLETED'
      ? (analysis.assessment || 'COMPLETED').replaceAll('_', ' ')
      : analysis?.status
        ? analysis.status.replaceAll('_', ' ')
        : activeModelMeta && !activeModelMeta.enabled
          ? 'MODEL UNAVAILABLE'
          : activeModelMeta && !activeModelMeta.checkpoint_available
            ? 'CHECKPOINT MISSING'
            : 'NOT RUN YET';

  return (
    <section
      className="vs-card vs-card--glow-cyan vs-tamper-ai"
      data-testid="ai-forensic-section"
    >
      <div className="vs-tamper-ai__head">
        <div className="vs-card-head__title">
          <Sparkles size={18} aria-hidden="true" />
          <h2>
            AI Manipulation Detection {isPdf ? `· Page ${currentPage} of ${effectivePageCount}` : ''}
          </h2>
        </div>

        <div className="vs-tamper-ai__controls">
          <select
            aria-label="Select AI forensic model"
            className="vs-tamper-ai__select"
            value={selectedModel}
            onChange={(e) => setSelectedModel(e.target.value)}
            disabled={loading}
          >
            <option value="trufor">TruFor (Noiseprint++ &amp; RGB CMX)</option>
            <option value="catnet">CAT-Net v2 (Unavailable — Blocked)</option>
          </select>

          {isPdf && effectivePageCount > 1 && onSelectPage && (
            <div className="vs-tamper-ai__pages">
              {Array.from({ length: effectivePageCount }, (_, i) => i + 1).map((p) => (
                <button
                  key={p}
                  type="button"
                  className={`vs-tamper__tab ${p === currentPage ? 'is-active' : ''}`}
                  onClick={() => onSelectPage(p)}
                >
                  P{p}
                  {analyzedPages.includes(p) ? ' •' : ''}
                </button>
              ))}
            </div>
          )}

          {analysis?.status === 'COMPLETED' && regions.length > 0 && (
            <button
              type="button"
              className={`vs-tamper__tab ${showRegions ? 'is-active' : ''}`}
              onClick={() => setShowRegions((v) => !v)}
            >
              {showRegions ? 'Hide AI boxes' : 'Show AI boxes'}
            </button>
          )}

          {isPdf && effectivePageCount > 1 && (
            <Button
              variant="secondary"
              size="sm"
              onClick={handleRunAI}
              disabled={loading}
            >
              <RefreshCw size={14} aria-hidden="true" />
              <span>
                {isCurrentPageRunning ? `Running P${currentPage}...` : `Page ${currentPage} Only`}
              </span>
            </Button>
          )}

          <Button
            variant="primary"
            size="sm"
            onClick={isPdf && effectivePageCount > 1 ? handleRunAllAI : handleRunAI}
            disabled={loading}
            data-testid="run-ai-forensic-btn"
          >
            <RefreshCw size={14} aria-hidden="true" />
            <span>
              {loading
                ? runningPages.length > 1
                  ? `Running All ${runningPages.length} Pages...`
                  : `Running AI (P${runningPages[0] || currentPage})...`
                : isPdf && effectivePageCount > 1
                  ? `Run All ${effectivePageCount} Pages`
                  : 'Run AI Analysis'}
            </span>
          </Button>
        </div>
      </div>

      {/* Model & Hardware Metadata Strip */}
      <div className="vs-tamper-ai__meta">
        <RiskBadge level={statusBadgeLevel} label={statusBadgeLabel} />
        <span className="vs-tamper__chip">
          <Cpu size={12} aria-hidden="true" />{' '}
          {analysis?.device || (deviceInfo?.cuda_available ? 'cuda:0' : 'cpu')}
        </span>
        {analysis?.model_version && (
          <span className="vs-tamper__chip">
            {analysis.model_name} v{analysis.model_version}
          </span>
        )}
        {analysis?.checkpoint_identifier && (
          <span className="vs-tamper__chip">{analysis.checkpoint_identifier}</span>
        )}
        {analysis?.inference_time_ms !== null && analysis?.inference_time_ms !== undefined && (
          <span className="vs-tamper__chip">{analysis.inference_time_ms} ms</span>
        )}
        {analysis?.input_source_type && (
          <span className="vs-tamper__chip">
            Input: {analysis.input_source_type === 'pdf_rendered_page' ? `Rendered PDF Page ${currentPage}` : 'Original Image'}
          </span>
        )}
        {analysis?.status === 'COMPLETED' &&
          analysis?.manipulation_score !== null &&
          analysis?.manipulation_score !== undefined && (
            <span className="vs-tamper__chip is-warn" title={rawMeta.score_calibration_notice || 'Uncalibrated raw model score'}>
              Raw TruFor Score (uncalibrated): {Number(analysis.manipulation_score).toFixed(4)}
            </span>
          )}
        {modelReliability?.available && (
          <span
            className={`vs-tamper__chip ${
              modelReliability.level === 'HIGH'
                ? 'is-ok'
                : modelReliability.level === 'LOW'
                  ? 'is-danger'
                  : 'is-warn'
            }`}
          >
            Reliability: {modelReliability.level} ({Number(modelReliability.overall_mean).toFixed(2)})
          </span>
        )}
        {physicalDamage && (
          <span
            className={`vs-tamper__chip ${
              physicalDamage.damage_detected ? 'is-warn' : 'is-ok'
            }`}
          >
            Physical Damage: {physicalDamage.overall_damage_level}
          </span>
        )}
        {isPdf &&
          effectivePageCount > 1 &&
          Object.keys(pageSummaries).length > 0 &&
          Array.from({ length: effectivePageCount }, (_, i) => i + 1).map((p) => {
            const pSum = pageSummaries[p];
            if (!pSum) return null;
            const label =
              pSum.status === 'COMPLETED'
                ? (pSum.assessment || 'COMPLETED').replaceAll('_', ' ')
                : (pSum.status || 'UNKNOWN').replaceAll('_', ' ');
            return (
              <button
                key={`sum-${p}`}
                type="button"
                className={`vs-tamper__chip ${p === currentPage ? 'is-ok' : ''}`}
                style={{ cursor: 'pointer' }}
                onClick={() => onSelectPage && onSelectPage(p)}
                title={`View AI result for page ${p}`}
              >
                P{p}: {label}
              </button>
            );
          })}
      </div>

      {activeModelMeta?.blocker && (
        <div className="vs-tamper__placeholder is-error" role="status">
          <AlertTriangle size={16} aria-hidden="true" />
          <span>
            <strong>{activeModelMeta.display_name} blocked:</strong> {activeModelMeta.blocker}
          </span>
        </div>
      )}

      {errorMsg && (
        <div className="vs-tamper__placeholder is-error" role="alert">
          <AlertTriangle size={16} aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}

      {evidenceError && (
        <div className="vs-tamper__placeholder is-error" role="alert">
          <AlertTriangle size={16} aria-hidden="true" />
          <span>{evidenceError}</span>
        </div>
      )}

      {fetching || isCurrentPageRunning ? (
        <div className="vs-tamper__placeholder">
          <span>
            {isCurrentPageRunning
              ? runningPages.length > 1
                ? `Executing ${selectedModel} neural inference across pages ${runningPages.join(', ')} (simultaneous batch)...`
                : `Executing ${selectedModel} neural inference on ${isPdf ? `rendered page ${currentPage}` : 'original image'}...`
              : `Loading persisted AI results for page ${currentPage}...`}
          </span>
        </div>
      ) : !analysis || analysis.status !== 'COMPLETED' ? (
        <div className="vs-tamper__placeholder" data-testid="ai-empty-state">
          <MinusCircle size={18} aria-hidden="true" />
          <span>
            {analysis?.status === 'MODEL_UNAVAILABLE'
              ? `AI model unavailable: ${analysis.error_message || 'Checkpoint or runtime missing.'}`
              : analysis?.status === 'UNSUPPORTED_FORMAT'
                ? `Unsupported format: ${analysis.error_message}`
                : analysis?.status === 'ANALYSIS_FAILED'
                  ? `AI inference failed: ${analysis.error_message}`
                  : `No completed AI inference stored for ${isPdf ? `page ${currentPage}` : 'this document'} with ${selectedModel}. Click Run AI Analysis to invoke the independent forensic engine.`}
          </span>
        </div>
      ) : (
        <div className="vs-tamper-ai__grid">
          {/* 1. Original vs AI regions */}
          <div className="vs-tamper__pane">
            <span className="vs-tamper__pane-tag">
              Original · {regions.length} AI region(s)
            </span>
            {activeOrigUrl ? (
              <div className="vs-tamper__img-viewport">
                <div className="vs-tamper__img-wrap">
                  <img
                    src={activeOrigUrl}
                    alt={`Original page ${currentPage} for AI comparison`}
                    className="vs-tamper__img"
                  />
                  {showRegions &&
                    regions.map((r, idx) => (
                      <div
                        key={`ai-reg-${idx}`}
                        className="vs-tamper__bbox is-danger vs-tamper-ai__bbox-thin"
                        style={{
                          left: `${r.nx1 * 100}%`,
                          top: `${r.ny1 * 100}%`,
                          width: `${Math.max(1, (r.nx2 - r.nx1) * 100)}%`,
                          height: `${Math.max(1, (r.ny2 - r.ny1) * 100)}%`,
                        }}
                        title={`${r.region_type || 'UNKNOWN'} — ${r.label || `AI Region ${idx + 1}`}${
                          r.mean_reliability !== null && r.mean_reliability !== undefined
                            ? ` (reliability: ${Number(r.mean_reliability).toFixed(2)})`
                            : ''
                        }`}
                      />
                    ))}
                </div>
              </div>
            ) : (
              <div className="vs-tamper__placeholder">
                <span>Original preview unavailable.</span>
              </div>
            )}
          </div>

          {/* 2. Manipulation Localization Heatmap */}
          <div className="vs-tamper__pane">
            <div className="vs-tamper-ai__pane-head">
              <span className="vs-tamper__pane-tag">AI Manipulation Heatmap (Inferno)</span>
              {locUrl && (
                <button
                  type="button"
                  className="vs-tamper__ev-btn"
                  onClick={() => setInspectModal('localization')}
                >
                  <Eye size={12} aria-hidden="true" />
                  <span>Inspect</span>
                </button>
              )}
            </div>
            {locUrl ? (
              <div className="vs-tamper__img-viewport">
                <img
                  src={locUrl}
                  alt={`AI manipulation localization heatmap page ${currentPage}`}
                  className="vs-tamper__img"
                />
              </div>
            ) : (
              <div className="vs-tamper__placeholder">
                <span>Localization map unavailable.</span>
              </div>
            )}
          </div>

          {/* 3. Reliability Map */}
          <div className="vs-tamper__pane">
            <div className="vs-tamper-ai__pane-head">
              <span className="vs-tamper__pane-tag">AI Reliability Map (Viridis)</span>
              {relUrl && (
                <button
                  type="button"
                  className="vs-tamper__ev-btn"
                  onClick={() => setInspectModal('reliability')}
                >
                  <Eye size={12} aria-hidden="true" />
                  <span>Inspect</span>
                </button>
              )}
            </div>
            {relUrl ? (
              <div className="vs-tamper__img-viewport">
                <img
                  src={relUrl}
                  alt={`AI reliability map page ${currentPage}`}
                  className="vs-tamper__img"
                />
              </div>
            ) : (
              <div className="vs-tamper__placeholder">
                <span>Reliability map unavailable.</span>
              </div>
            )}
          </div>
        </div>
      )}

      <p className="vs-tamper__disclaimer">
        Independent AI forensic evidence (separate from traditional Phase 4 modules; raw TruFor scores are uncalibrated neural outputs, never fraud probabilities, and never combined with physical-damage cues).{' '}
        {activeModelMeta?.license ? `License: ${activeModelMeta.license}.` : ''}
      </p>

      {analysis?.status === 'COMPLETED' && (physicalDamage || modelReliability || reviewRec) && (
        <div className="vs-tamper-ai__context" data-testid="ai-damage-context-panel">
          <div className="vs-tamper-ai__card">
            <strong>How to Interpret TruFor Attention Maps</strong>
            <ul className="vs-tamper-ai__list">
              {interpretationNotice.map((line, idx) => (
                <li key={`interp-${idx}`}>{line}</li>
              ))}
            </ul>
          </div>

          {reviewRec && (
            <div className="vs-tamper-ai__card">
              <strong>Manual Review Recommendation ({reviewRec.code})</strong>
              <p>{reviewRec.message}</p>
            </div>
          )}

          <div className="vs-tamper-ai__context-grid">
            <div className="vs-tamper-ai__card">
              <strong>Region-Aware Physical Damage ({physicalDamage?.overall_damage_level || 'UNKNOWN'})</strong>
              {damageObs.length === 0 ? (
                <p>No prominent creases, tears, or diffuse discoloration stains detected (portraits, stamps, MRZ, and security patterns are excluded from stain alerts).</p>
              ) : (
                <ul className="vs-tamper-ai__list">
                  {damageObs.map((obs, idx) => (
                    <li key={`${obs.category}-${idx}`}>
                      <strong>{obs.label} ({obs.severity}):</strong> {obs.detail}
                    </li>
                  ))}
                </ul>
              )}
              {regionAssessments.length > 0 && (
                <div className="vs-tamper-ai__regions">
                  {regionAssessments.map((ra, idx) => (
                    <div key={`ra-${idx}`} className="vs-tamper-ai__region-row">
                      <span className="vs-tamper__chip">{ra.region_type || 'UNKNOWN'}</span>
                      <span className={`vs-tamper__chip ${ra.severity === 'NONE' ? 'is-ok' : 'is-warn'}`}>
                        {ra.severity}
                      </span>
                      <span>
                        <strong>{ra.observed_characteristic}</strong> — {ra.explanation}{' '}
                        {ra.manual_inspection_required ? <em>(Manual inspection required)</em> : null}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="vs-tamper-ai__card">
              <strong>Reliability Limitations &amp; Image Quality</strong>
              {modelReliability?.available && (
                <p>
                  Mean reliability: <strong>{Number(modelReliability.overall_mean).toFixed(3)}</strong> · Min:{' '}
                  <strong>{Number(modelReliability.overall_min).toFixed(3)}</strong>
                  {modelReliability.flagged_region_min_reliability !== null &&
                  modelReliability.flagged_region_min_reliability !== undefined ? (
                    <>
                      {' '}· Flagged region min:{' '}
                      <strong>{Number(modelReliability.flagged_region_min_reliability).toFixed(3)}</strong>
                    </>
                  ) : null}
                </p>
              )}
              {reliabilityLimits.length > 0 ? (
                <ul className="vs-tamper-ai__list">
                  {reliabilityLimits.map((rl, idx) => (
                    <li key={`rl-${idx}`}>
                      <strong>
                        {rl.reason} [{rl.affected_region}]:
                      </strong>{' '}
                      {rl.explanation} <em>Impact:</em> {rl.impact_on_interpretation}
                    </li>
                  ))}
                </ul>
              ) : qualityLimits.length === 0 ? (
                <p>No major overexposure, blur, compression, glare, or perspective limitations detected.</p>
              ) : (
                <ul className="vs-tamper-ai__list">
                  {qualityLimits.map((lim, idx) => (
                    <li key={`lim-${idx}`}>{lim}</li>
                  ))}
                </ul>
              )}
            </div>
          </div>
        </div>
      )}

      <Modal
        isOpen={Boolean(inspectModal)}
        onClose={() => setInspectModal(null)}
        title={
          inspectModal === 'reliability'
            ? `AI Reliability Map — Page ${currentPage}`
            : `AI Manipulation Localization — Page ${currentPage}`
        }
        maxWidth="780px"
      >
        {inspectModal && (
          <div className="vs-tamper-modal">
            <div className="vs-tamper-modal__img-wrap">
              <img
                src={inspectModal === 'reliability' ? relUrl : locUrl}
                alt={`AI ${inspectModal} inspection page ${currentPage}`}
                className="vs-tamper__img"
              />
            </div>
            {regions.length > 0 && inspectModal === 'localization' && (
              <pre className="vs-tamper-modal__json">{JSON.stringify(regions, null, 2)}</pre>
            )}
            {analysis?.raw_metadata && (
              <pre className="vs-tamper-modal__json">
                {JSON.stringify(analysis.raw_metadata, null, 2)}
              </pre>
            )}
          </div>
        )}
      </Modal>
    </section>
  );
}
