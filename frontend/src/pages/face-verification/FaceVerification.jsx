import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Camera,
  CheckCircle2,
  Eye,
  ShieldCheck,
  Upload,
  UserCheck,
  XCircle,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import { useScreening } from '../../hooks/useScreening';
import { fetchDocumentPageBlobUrl, fetchDocumentPagesMeta } from '../../services/documentService';
import {
  fetchFaceVerificationResults,
  fetchPrivateSelfieBlobUrl,
  submitFaceVerificationReview,
  verifyFaceForScreening,
} from '../../services/faceVerificationService';
import './FaceVerification.css';

function formatFaceError(err, fallback) {
  const status = err?.response?.status;
  const msg = err?.response?.data?.message || err?.message;
  if (status === 401) return 'Authentication required (401). Please sign in again.';
  if (status === 403) return 'Access denied (403) for this screening case.';
  if (status === 404) return msg || 'Requested biometric resource was not found (404).';
  if (status === 503) return msg || 'Face verification model weights are unavailable (503).';
  return msg || fallback;
}

function outcomeBadgeLevel(status) {
  if (status === 'MATCH') return 'NO_ANOMALY_DETECTED';
  if (status === 'NO_MATCH' || status === 'PROCESSING_FAILED') return 'ANALYSIS_FAILED';
  return 'NEEDS_REVIEW';
}

export default function FaceVerification() {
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

  const isPdf = Boolean(
    uploadedFile?.isPdf || String(uploadedFile?.name || '').toLowerCase().endsWith('.pdf')
  );

  const [sourcePage, setSourcePage] = useState(1);
  const [pageCount, setPageCount] = useState(1);
  const [docPreviewUrl, setDocPreviewUrl] = useState('');
  const [docPreviewError, setDocPreviewError] = useState('');

  const [consentGiven, setConsentGiven] = useState(false);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [captureSource, setCaptureSource] = useState('upload');
  const [selfieBlob, setSelfieBlob] = useState(null);
  const [selfieFilename, setSelfieFilename] = useState('selfie.jpg');
  const [selfiePreviewUrl, setSelfiePreviewUrl] = useState('');

  const [verification, setVerification] = useState(null);
  const [modelsInfo, setModelsInfo] = useState(null);
  const [persistedSelfieUrl, setPersistedSelfieUrl] = useState('');
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const [reviewNotes, setReviewNotes] = useState('');
  const [reviewSaving, setReviewSaving] = useState(false);
  const [reviewMessage, setReviewMessage] = useState('');

  const videoRef = useRef(null);
  const streamRef = useRef(null);
  const fileInputRef = useRef(null);
  const docUrlRef = useRef('');
  const selfieUrlRef = useRef('');
  const persistedSelfieRef = useRef('');

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  }, []);

  useEffect(() => {
    return () => {
      stopCamera();
      if (docUrlRef.current) URL.revokeObjectURL(docUrlRef.current);
      if (selfieUrlRef.current) URL.revokeObjectURL(selfieUrlRef.current);
      if (persistedSelfieRef.current) URL.revokeObjectURL(persistedSelfieRef.current);
    };
  }, [stopCamera]);

  // Load PDF page count
  useEffect(() => {
    if (!documentId) return;
    let cancelled = false;
    (async () => {
      try {
        const meta = await fetchDocumentPagesMeta(documentId);
        if (!cancelled && meta?.page_count) setPageCount(Number(meta.page_count));
      } catch {
        // Keep default 1 page
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [documentId]);

  // Load authentic private document preview (handles both PDF pages and images)
  useEffect(() => {
    if (!documentId) return undefined;
    let cancelled = false;
    setDocPreviewError('');

    if (!isPdf && uploadedFile?.isImage && uploadedFile?.previewUrl) {
      setDocPreviewUrl(uploadedFile.previewUrl);
      return undefined;
    }

    (async () => {
      try {
        const url = await fetchDocumentPageBlobUrl(documentId, sourcePage);
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        if (docUrlRef.current) URL.revokeObjectURL(docUrlRef.current);
        docUrlRef.current = url;
        setDocPreviewUrl(url);
      } catch (err) {
        if (!cancelled) {
          setDocPreviewError(formatFaceError(err, 'Unable to load private document portrait.'));
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [documentId, sourcePage, isPdf, uploadedFile?.isImage, uploadedFile?.previewUrl]);

  // Load persisted verification results + model readiness
  const loadResults = useCallback(async () => {
    if (!screeningId) return;
    try {
      const data = await fetchFaceVerificationResults(screeningId);
      setVerification(data?.verification || null);
      setModelsInfo(data?.models || null);
      if (data?.verification?.officer_review_notes) {
        setReviewNotes(data.verification.officer_review_notes);
      }
    } catch (err) {
      setErrorMsg(formatFaceError(err, 'Unable to load face verification results.'));
    }
  }, [screeningId]);

  useEffect(() => {
    loadResults();
  }, [loadResults]);

  // Load private persisted selfie when verification exists
  useEffect(() => {
    let cancelled = false;
    if (persistedSelfieRef.current) {
      URL.revokeObjectURL(persistedSelfieRef.current);
      persistedSelfieRef.current = '';
    }
    setPersistedSelfieUrl('');

    if (!verification?.id || !verification?.selfie_preview_url) return undefined;
    (async () => {
      try {
        const url = await fetchPrivateSelfieBlobUrl(verification.id);
        if (cancelled) {
          URL.revokeObjectURL(url);
          return;
        }
        persistedSelfieRef.current = url;
        setPersistedSelfieUrl(url);
      } catch {
        // Selfie may be purged by retention policy; handle gracefully
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [verification?.id, verification?.selfie_preview_url]);

  const handleEnableCamera = async () => {
    setCameraError('');
    if (!consentGiven) {
      setCameraError('Please check the biometric consent box before activating the camera.');
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError('Camera API is not available in this browser. Use the image upload fallback.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraActive(true);
      if (videoRef.current) {
        videoRef.current.srcObject = stream;
        await videoRef.current.play();
      }
    } catch (err) {
      setCameraError(
        err?.name === 'NotAllowedError'
          ? 'Camera permission was denied. Grant permission or use the static image upload fallback.'
          : 'Unable to access camera device. Use the static image upload fallback.'
      );
    }
  };

  useEffect(() => {
    if (cameraActive && videoRef.current && streamRef.current) {
      videoRef.current.srcObject = streamRef.current;
      videoRef.current.play().catch(() => {});
    }
  }, [cameraActive]);

  const handleCaptureFrame = () => {
    const video = videoRef.current;
    if (!video) return;
    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob(
      (blob) => {
        if (!blob) return;
        if (selfieUrlRef.current) URL.revokeObjectURL(selfieUrlRef.current);
        const url = URL.createObjectURL(blob);
        selfieUrlRef.current = url;
        setSelfieBlob(blob);
        setSelfieFilename('camera_capture.jpg');
        setSelfiePreviewUrl(url);
        setCaptureSource('camera');
        stopCamera();
      },
      'image/jpeg',
      0.92
    );
  };

  const handleFileSelected = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (selfieUrlRef.current) URL.revokeObjectURL(selfieUrlRef.current);
    const url = URL.createObjectURL(file);
    selfieUrlRef.current = url;
    setSelfieBlob(file);
    setSelfieFilename(file.name || 'uploaded_selfie.jpg');
    setSelfiePreviewUrl(url);
    setCaptureSource('upload');
    setCameraError('');
    stopCamera();
  };

  const handleRetake = () => {
    if (selfieUrlRef.current) URL.revokeObjectURL(selfieUrlRef.current);
    selfieUrlRef.current = '';
    setSelfieBlob(null);
    setSelfiePreviewUrl('');
    setCaptureSource('upload');
  };

  const handleVerify = async () => {
    if (!screeningId) {
      setErrorMsg('No active screening case ID found. Complete Step 1 upload first.');
      return;
    }
    if (!consentGiven) {
      setErrorMsg('Explicit biometric consent is required before running face verification.');
      return;
    }
    if (!selfieBlob) {
      setErrorMsg('Capture a live selfie or upload a selfie image first.');
      return;
    }
    setLoading(true);
    setErrorMsg('');
    setReviewMessage('');
    try {
      const data = await verifyFaceForScreening(screeningId, {
        selfieBlob,
        filename: selfieFilename,
        consentGiven: true,
        captureSource,
        page: sourcePage,
      });
      setVerification(data?.verification || null);
    } catch (err) {
      const failedRec = err?.response?.data?.errors?.verification;
      if (failedRec) setVerification(failedRec);
      setErrorMsg(formatFaceError(err, 'Face verification request failed.'));
    } finally {
      setLoading(false);
    }
  };

  const handleOfficerReview = async (decision) => {
    if (!verification?.id) return;
    setReviewSaving(true);
    setReviewMessage('');
    try {
      const data = await submitFaceVerificationReview(verification.id, {
        decision,
        notes: reviewNotes,
      });
      setVerification(data?.verification || verification);
      setReviewMessage(`Officer review recorded: ${decision}.`);
    } catch (err) {
      setErrorMsg(formatFaceError(err, 'Unable to record officer review decision.'));
    } finally {
      setReviewSaving(false);
    }
  };

  const displayedSelfieUrl = selfiePreviewUrl || persistedSelfieUrl;
  const docFaceBox = verification?.document_face?.normalized_bbox || null;
  const selfieFaceBox = verification?.selfie_face?.normalized_bbox || null;

  if (!documentId || !screeningId) {
    return (
      <DashboardLayout
        title="Face"
        accentTitle="Verification"
        subtitle="Biometric 1:1 portrait comparison and presentation-attack assessment."
        breadcrumbs={[
          { label: 'Workspace', path: '/dashboard' },
          { label: 'Screening', path: '/screening/new' },
          { label: 'Face Verification' },
        ]}
        bannerIcon={UserCheck}
      >
        <ScreeningStepper currentStep={6} />
        <section className="vs-card vs-face__empty">
          <h2>No Screening Case Staged</h2>
          <p>Upload a document and create a screening case in Step 1 before running face verification.</p>
          <Button variant="primary" onClick={() => navigate('/screening/new')}>
            <span>Go to New Screening</span>
          </Button>
        </section>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout
      title="Face"
      accentTitle="Verification"
      subtitle="Privacy-conscious 1:1 document portrait comparison and passive anti-spoofing."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Face Verification' },
      ]}
      bannerIcon={UserCheck}
    >
      <ScreeningStepper currentStep={6} />

      {/* Consent & Purpose Disclosure */}
      <section className="vs-card vs-face__consent">
        <label className="vs-face__consent-label">
          <input
            type="checkbox"
            checked={consentGiven}
            onChange={(e) => setConsentGiven(e.target.checked)}
          />
          <span>
            <strong>Explicit Biometric Consent:</strong> I confirm the subject consented to one-to-one
            portrait comparison against this screening document solely for identity verification. Raw
            facial embeddings are processed temporarily in memory only and are never stored or logged.
          </span>
        </label>
        {modelsInfo && (
          <div className="vs-face__model-chips">
            <span className="vs-face__tag">
              Detector: {modelsInfo.detector?.name} ({modelsInfo.detector?.available ? 'Ready' : 'Missing'})
            </span>
            <span className="vs-face__tag">
              Embedder: {modelsInfo.embedder?.name} ({modelsInfo.embedder?.available ? 'Ready' : 'Missing'})
            </span>
            <span className="vs-face__tag">
              PAD: {modelsInfo.liveness?.name} ({modelsInfo.liveness?.available ? 'Ready' : 'Missing'})
            </span>
          </div>
        )}
      </section>

      {errorMsg && (
        <div className="vs-status-banner is-error" role="alert" style={{ marginBottom: '16px' }}>
          <AlertTriangle size={18} aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="vs-face__grid">
        {/* Left: Dual Comparison & Capture */}
        <section className="vs-card vs-card--glow-cyan vs-face__compare-card">
          <div className="vs-face__head-row">
            <h2>Portrait &amp; Selfie Comparison</h2>
            {isPdf && pageCount > 1 && (
              <div className="vs-face__capture-actions">
                <Button size="sm" variant="secondary" disabled={sourcePage <= 1} onClick={() => setSourcePage((p) => p - 1)}>
                  Prev
                </Button>
                <span className="vs-face__tag">
                  Page {sourcePage} of {pageCount}
                </span>
                <Button size="sm" variant="secondary" disabled={sourcePage >= pageCount} onClick={() => setSourcePage((p) => p + 1)}>
                  Next
                </Button>
              </div>
            )}
          </div>

          <div className="vs-face__dual">
            {/* Document Portrait */}
            <div className="vs-face__portrait-box">
              <span className="vs-face__label">Document Source (P{sourcePage})</span>
              <div className="vs-face__frame is-fit">
                {docPreviewUrl ? (
                  <div className="vs-face__img-wrap">
                    <img src={docPreviewUrl} alt={`Document page ${sourcePage} portrait`} className="vs-face__img-fit" />
                    {docFaceBox && (
                      <div
                        className="vs-face__bbox"
                        style={{
                          left: `${docFaceBox.nx1 * 100}%`,
                          top: `${docFaceBox.ny1 * 100}%`,
                          width: `${(docFaceBox.nx2 - docFaceBox.nx1) * 100}%`,
                          height: `${(docFaceBox.ny2 - docFaceBox.ny1) * 100}%`,
                        }}
                      />
                    )}
                  </div>
                ) : (
                  <div className="vs-face__placeholder">{docPreviewError || 'Loading preview...'}</div>
                )}
              </div>
              <span className="vs-face__caption">
                {verification?.document_face?.detected
                  ? `Face detected (${verification.document_face.face_count} found)`
                  : 'Face detection runs on verification'}
              </span>
            </div>

            <div className="vs-face__swap" aria-hidden="true">
              <UserCheck size={24} />
            </div>

            {/* Live Selfie / Upload */}
            <div className="vs-face__portrait-box">
              <span className="vs-face__label">
                {captureSource === 'camera' ? 'Live Camera Capture' : 'Submitted Selfie'}
              </span>
              <div className="vs-face__frame is-fit">
                {cameraActive ? (
                  <video ref={videoRef} playsInline muted className="vs-face__img-fit" />
                ) : displayedSelfieUrl ? (
                  <div className="vs-face__img-wrap">
                    <img src={displayedSelfieUrl} alt="Submitted selfie preview" className="vs-face__img-fit" />
                    {selfieFaceBox && (
                      <div
                        className="vs-face__bbox"
                        style={{
                          left: `${selfieFaceBox.nx1 * 100}%`,
                          top: `${selfieFaceBox.ny1 * 100}%`,
                          width: `${(selfieFaceBox.nx2 - selfieFaceBox.nx1) * 100}%`,
                          height: `${(selfieFaceBox.ny2 - selfieFaceBox.ny1) * 100}%`,
                        }}
                      />
                    )}
                    <span className={`vs-face__live-pill ${captureSource === 'camera' ? 'is-cam' : 'is-upload'}`}>
                      {captureSource === 'camera' ? 'CAM' : 'UPLOAD'}
                    </span>
                  </div>
                ) : (
                  <div className="vs-face__placeholder">No selfie captured yet</div>
                )}
              </div>

              <div className="vs-face__capture-actions">
                {!cameraActive ? (
                  <>
                    <Button size="sm" variant="secondary" onClick={handleEnableCamera}>
                      <Camera size={13} aria-hidden="true" />
                      <span>Enable Camera</span>
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => fileInputRef.current?.click()}>
                      <Upload size={13} aria-hidden="true" />
                      <span>Upload Image</span>
                    </Button>
                    {selfiePreviewUrl && (
                      <Button size="sm" variant="secondary" onClick={handleRetake}>
                        Retake
                      </Button>
                    )}
                  </>
                ) : (
                  <>
                    <Button size="sm" variant="primary" onClick={handleCaptureFrame}>
                      Capture Frame
                    </Button>
                    <Button size="sm" variant="secondary" onClick={stopCamera}>
                      Cancel
                    </Button>
                  </>
                )}
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="image/jpeg,image/png,image/webp"
                  onChange={handleFileSelected}
                  hidden
                />
              </div>
              {cameraError && <span className="vs-face__err-note">{cameraError}</span>}
              {captureSource === 'upload' && selfieBlob && (
                <span className="vs-face__caption">
                  Static upload: liveness will be reported as LIVENESS_NOT_VERIFIED.
                </span>
              )}
            </div>
          </div>

          <div className="vs-face__run-bar">
            <Button
              variant="primary"
              size="lg"
              onClick={handleVerify}
              disabled={loading || !selfieBlob || !consentGiven}
            >
              <ShieldCheck size={16} aria-hidden="true" />
              <span>{loading ? 'Running Verification Pipeline...' : 'Run Face Verification'}</span>
            </Button>
          </div>
        </section>

        {/* Right: Real Results Dashboard */}
        <section className="vs-card vs-card--glow-purple vs-face__result-card">
          <div className="vs-face__head-row">
            <h2>Verification Results</h2>
            {verification && (
              <RiskBadge
                level={outcomeBadgeLevel(verification.verification_status)}
                label={verification.verification_status.replaceAll('_', ' ')}
              />
            )}
          </div>

          {!verification ? (
            <div className="vs-face__placeholder is-tall">
              No verification executed yet for this screening case. Grant biometric consent, capture or
              upload a selfie, and click <strong>Run Face Verification</strong>.
            </div>
          ) : (
            <>
              <div className="vs-face__score-band">
                <div className="vs-face__score-metric">
                  <span>Cosine Similarity (Raw)</span>
                  <strong>
                    {verification.similarity_score !== null && verification.similarity_score !== undefined
                      ? Number(verification.similarity_score).toFixed(4)
                      : 'N/A'}
                  </strong>
                  <small>{verification.threshold_version || 'uncalibrated'}</small>
                </div>
                <div className="vs-face__verdict-copy">
                  <p>{verification.explanation}</p>
                  <p className="vs-face__disclaimer">{verification.probability_disclaimer}</p>
                </div>
              </div>

              <div className="vs-face__checks-box">
                <h3>Checks &amp; Model Metadata</h3>
                <ul className="vs-face__checks-list">
                  <li>
                    <Eye size={14} aria-hidden="true" />
                    <span>Liveness / Anti-Spoofing</span>
                    <strong>
                      {verification.liveness_status}
                      {verification.liveness_details?.advisory_only ? ' (advisory)' : ''}
                    </strong>
                  </li>
                  <li>
                    <CheckCircle2 size={14} aria-hidden="true" />
                    <span>Document Quality</span>
                    <strong>{verification.document_quality?.overall_status || 'UNKNOWN'}</strong>
                  </li>
                  <li>
                    <CheckCircle2 size={14} aria-hidden="true" />
                    <span>Selfie Quality</span>
                    <strong>{verification.selfie_quality?.overall_status || 'UNKNOWN'}</strong>
                  </li>
                  <li>
                    <UserCheck size={14} aria-hidden="true" />
                    <span>Model &amp; Runtime</span>
                    <strong>
                      {verification.model_name || 'N/A'} ({verification.processing_time_ms ?? '—'} ms)
                    </strong>
                  </li>
                </ul>
              </div>

              {verification.liveness_details?.explanation && (
                <p className="vs-face__disclaimer">{verification.liveness_details.explanation}</p>
              )}

              {Array.isArray(verification.stages) && verification.stages.length > 0 && (
                <div className="vs-face__checks-box">
                  <h3>Pipeline Stages</h3>
                  <ul className="vs-face__checks-list">
                    {verification.stages.map((st, idx) => (
                      <li key={`${st.stage}-${idx}`}>
                        {st.status === 'COMPLETED' ? (
                          <CheckCircle2 size={14} className="ok" aria-hidden="true" />
                        ) : (
                          <XCircle size={14} aria-hidden="true" />
                        )}
                        <span>{st.stage.replaceAll('_', ' ')}</span>
                        <strong>{st.status}</strong>
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Explicit Human Officer Review */}
              <div className="vs-face__review-box">
                <h3>Officer Review ({verification.officer_review_decision})</h3>
                {verification.reviewed_by_name && (
                  <span className="vs-face__caption">
                    Last reviewed by <strong>{verification.reviewed_by_name}</strong> ({verification.reviewed_by_email})
                    {verification.reviewed_at ? ` at ${new Date(verification.reviewed_at).toLocaleString()}` : ''}
                  </span>
                )}
                <textarea
                  rows={2}
                  className="vs-face__notes"
                  placeholder="Optional officer review notes..."
                  value={reviewNotes}
                  onChange={(e) => setReviewNotes(e.target.value)}
                />
                <div className="vs-face__capture-actions">
                  <Button size="sm" variant="primary" disabled={reviewSaving} onClick={() => handleOfficerReview('APPROVED')}>
                    Approve
                  </Button>
                  <Button size="sm" variant="secondary" disabled={reviewSaving} onClick={() => handleOfficerReview('ESCALATED')}>
                    Escalate
                  </Button>
                  <Button size="sm" variant="secondary" disabled={reviewSaving} onClick={() => handleOfficerReview('REJECTED')}>
                    Reject
                  </Button>
                </div>
                {reviewMessage && <span className="vs-face__caption">{reviewMessage}</span>}
              </div>
            </>
          )}
        </section>
      </div>

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/tampering')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Tampering Detection</span>
        </Button>
        <Button variant="primary" size="lg" onClick={() => navigate('/screening/risk-assessment')}>
          <span>Continue to Risk Assessment</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>
    </DashboardLayout>
  );
}
