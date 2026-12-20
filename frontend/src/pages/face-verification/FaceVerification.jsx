import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Camera,
  CheckCircle2,
  Clock,
  Eye,
  MinusCircle,
  ScanFace,
  ShieldAlert,
  ShieldCheck,
  Upload,
  UserCheck,
  XCircle,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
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

/**
 * Semantic color token strictly separating technical completion, review states,
 * validated negative outcomes/errors, and unavailable/insufficient evidence.
 * Green is NEVER used to imply uncalibrated identity verification.
 */
function bannerHeadlineFor(assessmentStatus) {
  const s = String(assessmentStatus || '').toUpperCase();
  if (s === 'HIGH SIMILARITY DETECTED') return 'HIGH FACIAL SIMILARITY DETECTED';
  return assessmentStatus || 'REVIEW REQUIRED';
}

function qualityPillTone(tier, legacyUsable) {
  const t = String(tier || '').toUpperCase();
  if (t === 'GOOD') return 'success';
  if (t === 'DEGRADED') return 'warning';
  if (t === 'UNUSABLE') return 'neutral';
  return legacyUsable ? 'success' : 'neutral';
}

function formatQualityPillText(quality, tier) {
  const t = String(tier || '').toUpperCase();
  if (t === 'GOOD') return 'Q: GOOD';
  if (t === 'DEGRADED') return 'Q: DEGRADED (USABLE)';
  if (t === 'UNUSABLE') return `Q: ${quality?.overall_status || 'UNUSABLE'}`;
  return `Q: ${quality?.overall_status || 'UNKNOWN'}`;
}

function toneForAssessment(assessmentStatus) {
  const s = String(assessmentStatus || '').toUpperCase();
  if (s === 'MATCH THRESHOLD CALIBRATED') return 'success';
  if (s === 'BELOW MATCH THRESHOLD' || s === 'NO MATCH THRESHOLD CALIBRATED' || s === 'PROCESSING FAILED') return 'danger';
  if (s === 'INSUFFICIENT EVIDENCE') return 'neutral';
  return 'warning';
}

function toneForLiveness(livenessStatus) {
  const s = String(livenessStatus || '').toUpperCase();
  if (s === 'LIVE_EVIDENCE' || s === 'LIVE EVIDENCE' || s.includes('ADVISORY')) return 'warning';
  if (s === 'PRINT_ATTACK_SUSPECTED' || s === 'PRINT ATTACK SUSPECTED' || s === 'SCREEN_REPLAY_SUSPECTED' || s === 'SCREEN REPLAY SUSPECTED') {
    return 'danger';
  }
  if (s === 'LIVENESS_UNAVAILABLE' || s === 'LIVENESS UNAVAILABLE' || s === 'INSUFFICIENT_EVIDENCE' || s === 'INSUFFICIENT EVIDENCE') {
    return 'neutral';
  }
  return 'warning';
}

function toneForStage(stageKey, status) {
  const s = String(status || '').toUpperCase();
  if (s === 'COMPLETED' || s === 'APPROVED') return 'success';
  if (
    s === 'FAILED' ||
    s === 'PROCESSING_FAILED' ||
    s === 'MULTIPLE_FACES_DETECTED' ||
    s === 'BELOW_MATCH_THRESHOLD' ||
    s === 'NO_MATCH_THRESHOLD_CALIBRATED' ||
    s === 'PRINT_ATTACK_SUSPECTED' ||
    s === 'SCREEN_REPLAY_SUSPECTED' ||
    s === 'REJECTED'
  ) {
    return 'danger';
  }
  if (
    s === 'SKIPPED' ||
    s === 'NO_FACE_DETECTED' ||
    s === 'INSUFFICIENT_EVIDENCE' ||
    s === 'LIVENESS_UNAVAILABLE'
  ) {
    return 'neutral';
  }
  if (stageKey === 'similarity_analysis' && s === 'ABOVE_MATCH_THRESHOLD') return 'warning';
  if (stageKey === 'liveness_assessment' && (s === 'LIVE_EVIDENCE' || s === 'ADVISORY_LIVE_EVIDENCE')) return 'warning';
  return 'warning';
}

function formatDecisionLabel(decision) {
  const d = String(decision || 'PENDING').toUpperCase();
  if (d === 'APPROVED') return 'APPROVED';
  if (d === 'ESCALATED') return 'ESCALATED / MANUAL REVIEW';
  if (d === 'REJECTED') return 'REJECTED';
  return 'PENDING REVIEW';
}

function toneForDecision(decision) {
  const d = String(decision || 'PENDING').toUpperCase();
  if (d === 'APPROVED') return 'success';
  if (d === 'REJECTED') return 'danger';
  if (d === 'ESCALATED' || d === 'PENDING') return 'warning';
  return 'neutral';
}

function StageIcon({ tone }) {
  if (tone === 'success') return <CheckCircle2 size={14} aria-hidden="true" />;
  if (tone === 'danger') return <XCircle size={14} aria-hidden="true" />;
  if (tone === 'neutral') return <MinusCircle size={14} aria-hidden="true" />;
  return <AlertTriangle size={14} aria-hidden="true" />;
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
  const [reviewError, setReviewError] = useState('');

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
    setReviewError('');
    try {
      const data = await verifyFaceForScreening(screeningId, {
        selfieBlob,
        filename: selfieFilename,
        consentGiven: true,
        captureSource,
        page: sourcePage,
      });
      setVerification(data?.verification || null);
      setReviewNotes('');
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
    const trimmedNotes = reviewNotes.trim();
    const overrideNeedsReason = Boolean(verification.requires_override_reason);
    setReviewError('');
    setReviewMessage('');

    if (overrideNeedsReason && (decision === 'APPROVED' || decision === 'REJECTED') && !trimmedNotes) {
      setReviewError(
        'A written reason is required before manually approving or rejecting an uncalibrated or inconclusive biometric result.'
      );
      return;
    }

    setReviewSaving(true);
    try {
      const data = await submitFaceVerificationReview(verification.id, {
        decision,
        notes: trimmedNotes,
      });
      setVerification(data?.verification || verification);
      setReviewMessage(`Officer decision recorded: ${formatDecisionLabel(decision)} (AI model output preserved).`);
    } catch (err) {
      setReviewError(formatFaceError(err, 'Unable to record officer review decision.'));
    } finally {
      setReviewSaving(false);
    }
  };

  const displayedSelfieUrl = selfiePreviewUrl || persistedSelfieUrl;
  const docFaceBox = verification?.document_face?.normalized_bbox || null;
  const selfieFaceBox = verification?.selfie_face?.normalized_bbox || null;

  const assessmentStatus = verification?.assessment_status || '';
  const assessmentTone = toneForAssessment(assessmentStatus);
  const livenessDisplayStatus = verification?.liveness_display_status || verification?.liveness_status?.replaceAll('_', ' ') || '';
  const livenessTone = toneForLiveness(verification?.liveness_status);
  const decisionTone = toneForDecision(verification?.officer_review_decision);
  const pipelineStages = Array.isArray(verification?.pipeline_stages) ? verification.pipeline_stages : [];
  const pipelineSummary = verification?.pipeline_summary || null;
  const requiresOverrideReason = Boolean(verification?.requires_override_reason);
  const hasSimScore = verification?.similarity_score !== null && verification?.similarity_score !== undefined;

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

      {/* Consent & Model Readiness */}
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
            <span className={`vs-face__chip ${modelsInfo.detector?.available ? 'is-ready' : 'is-missing'}`}>
              Detector: {modelsInfo.detector?.name} ({modelsInfo.detector?.available ? 'Ready' : 'Missing'})
            </span>
            <span className={`vs-face__chip ${modelsInfo.embedder?.available ? 'is-ready' : 'is-missing'}`}>
              Embedder: {modelsInfo.embedder?.name} ({modelsInfo.embedder?.available ? 'Ready' : 'Missing'})
            </span>
            <span className={`vs-face__chip ${modelsInfo.liveness?.available ? 'is-ready' : 'is-missing'}`}>
              PAD: {modelsInfo.liveness?.name} ({modelsInfo.liveness?.available ? 'Ready' : 'Missing'})
            </span>
            <span className={`vs-face__chip ${modelsInfo.threshold_calibrated ? 'is-ready' : 'is-warn'}`}>
              Threshold: {modelsInfo.threshold_calibrated ? 'Calibrated' : 'Uncalibrated'}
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
        {/* Left Column: Dual Portrait Comparison + 9-Stage Pipeline */}
        <div className="vs-face__left-col">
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
                <div className="vs-face__meta-row">
                  <span className="vs-face__caption">
                    {verification?.document_face?.detected
                      ? `${verification.document_face.face_count} face detected`
                      : verification
                        ? 'No face detected'
                        : 'Pending detection'}
                  </span>
                  {verification?.document_quality?.overall_status && (
                    <span className={`vs-face__mini-pill is-${qualityPillTone(verification.document_quality_tier, verification.document_quality.usable)}`}>
                      {formatQualityPillText(verification.document_quality, verification.document_quality_tier)}
                    </span>
                  )}
                </div>
              </div>

              <div className="vs-face__swap" aria-hidden="true">
                <ScanFace size={24} />
              </div>

              {/* Submitted / Live Selfie */}
              <div className="vs-face__portrait-box">
                <span className="vs-face__label">
                  {captureSource === 'camera' || (verification?.capture_source === 'camera' && !selfieBlob)
                    ? 'Live Camera Capture'
                    : 'Submitted Selfie'}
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
                      <span
                        className={`vs-face__live-pill ${
                          (selfieBlob ? captureSource : verification?.capture_source) === 'camera'
                            ? 'is-cam'
                            : 'is-upload'
                        }`}
                      >
                        {(selfieBlob ? captureSource : verification?.capture_source) === 'camera' ? 'CAM' : 'STATIC'}
                      </span>
                    </div>
                  ) : (
                    <div className="vs-face__placeholder">No selfie captured yet</div>
                  )}
                </div>

                <div className="vs-face__meta-row">
                  <span className="vs-face__caption">
                    {verification?.selfie_face?.detected
                      ? `${verification.selfie_face.face_count} face detected`
                      : selfieBlob
                        ? 'Ready for verification'
                        : 'Pending capture'}
                  </span>
                  {verification?.selfie_quality?.overall_status && (
                    <span className={`vs-face__mini-pill is-${qualityPillTone(verification.selfie_quality_tier, verification.selfie_quality.usable)}`}>
                      {formatQualityPillText(verification.selfie_quality, verification.selfie_quality_tier)}
                    </span>
                  )}
                </div>

                <div className="vs-face__capture-actions">
                  {!cameraActive ? (
                    <>
                      <Button size="sm" variant="secondary" onClick={handleEnableCamera}>
                        <Camera size={13} aria-hidden="true" />
                        <span>Camera</span>
                      </Button>
                      <Button size="sm" variant="secondary" onClick={() => fileInputRef.current?.click()}>
                        <Upload size={13} aria-hidden="true" />
                        <span>Upload</span>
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

          {/* 9-Stage Pipeline Progress */}
          {pipelineStages.length > 0 && (
            <section className="vs-card vs-face__pipeline-card">
              <div className="vs-face__head-row">
                <h3>Verification Pipeline Progress</h3>
                {pipelineSummary && (
                  <span className="vs-face__tag">
                    {pipelineSummary.assessed} / {pipelineSummary.total_technical} technical stages assessed
                  </span>
                )}
              </div>
              {pipelineSummary && (
                <div className="vs-face__pipeline-summary">
                  <span className="vs-face__chip is-ready">{pipelineSummary.passed} passed</span>
                  <span className="vs-face__chip is-warn">{pipelineSummary.warnings} warnings</span>
                  <span className="vs-face__chip is-neutral">{pipelineSummary.unverified} unverified</span>
                  {pipelineSummary.not_completed > 0 && (
                    <span className="vs-face__chip is-missing">{pipelineSummary.not_completed} skipped / failed</span>
                  )}
                </div>
              )}
              <ol className="vs-face__pipeline-list">
                {pipelineStages.map((st, idx) => {
                  const tone = toneForStage(st.key, st.status);
                  return (
                    <li key={st.key} className={`vs-face__pipeline-item is-${tone}`}>
                      <span className="vs-face__stage-num">{idx + 1}</span>
                      <div className="vs-face__stage-body">
                        <span className="vs-face__stage-label">{st.label}</span>
                        {st.detail && <small className="vs-face__stage-detail">{st.detail}</small>}
                      </div>
                      <span className={`vs-face__status-pill is-${tone}`}>
                        <StageIcon tone={tone} />
                        <span>{String(st.status || '').replaceAll('_', ' ')}</span>
                      </span>
                    </li>
                  );
                })}
              </ol>
            </section>
          )}
        </div>

        {/* Right Column: Three Independent Assessment Sections */}
        <section className="vs-card vs-card--glow-purple vs-face__result-card">
          <div className="vs-face__head-row">
            <h2>Verification Results</h2>
            {verification?.processing_time_ms !== null && verification?.processing_time_ms !== undefined && (
              <span className="vs-face__tag">
                <Clock size={12} aria-hidden="true" /> {verification.processing_time_ms} ms
              </span>
            )}
          </div>

          {!verification ? (
            <div className="vs-face__placeholder is-tall">
              No verification executed yet for this screening case. Grant biometric consent, capture or
              upload a selfie, and click <strong>Run Face Verification</strong>.
            </div>
          ) : (
            <>
              {/* Top Biometric Assessment Banner — four independent results */}
              <div className={`vs-face__assessment-banner is-${assessmentTone}`}>
                <div className="vs-face__assessment-label">Biometric Assessment</div>
                <div className="vs-face__assessment-status">
                  <StageIcon tone={assessmentTone} />
                  <span>{bannerHeadlineFor(assessmentStatus)}</span>
                </div>
                <dl className="vs-face__summary-dl">
                  <div>
                    <dt>Raw cosine similarity</dt>
                    <dd>{hasSimScore ? Number(verification.similarity_score).toFixed(4) : 'N/A'}</dd>
                  </div>
                  <div>
                    <dt>{verification.threshold_calibrated ? 'Calibrated match threshold' : 'Calibration'}</dt>
                    <dd>
                      {verification.threshold_calibrated
                        ? verification.match_threshold !== null && verification.match_threshold !== undefined
                          ? Number(verification.match_threshold).toFixed(3)
                          : 'N/A'
                        : 'UNCALIBRATED (EXPERIMENTAL)'}
                    </dd>
                  </div>
                  <div>
                    <dt>Similarity interpretation</dt>
                    <dd>{verification.similarity_interpretation || 'NOT AVAILABLE'}</dd>
                  </div>
                  <div>
                    <dt>Liveness</dt>
                    <dd>{livenessDisplayStatus}</dd>
                  </div>
                  <div>
                    <dt>Document quality</dt>
                    <dd>{verification.document_quality_label || verification.document_quality?.overall_status || 'UNKNOWN'}</dd>
                  </div>
                  <div>
                    <dt>Selfie quality</dt>
                    <dd>{verification.selfie_quality_label || verification.selfie_quality?.overall_status || 'UNKNOWN'}</dd>
                  </div>
                  <div>
                    <dt>Officer decision</dt>
                    <dd className={`vs-face__summary-decision is-${decisionTone}`}>
                      {verification.decision_label || formatDecisionLabel(verification.officer_review_decision)}
                    </dd>
                  </div>
                </dl>
              </div>

              {/* A. FACE SIMILARITY */}
              <div className="vs-face__section">
                <div className="vs-face__section-head">
                  <h3>A. Face Similarity</h3>
                  <span className={`vs-face__status-pill is-${verification.threshold_calibrated ? 'success' : 'warning'}`}>
                    {verification.calibration_status || (verification.threshold_calibrated ? 'CALIBRATED' : 'UNCALIBRATED')}
                  </span>
                </div>

                <div className="vs-face__sim-grid">
                  <div className="vs-face__score-metric">
                    <span>Raw cosine similarity</span>
                    <strong>{hasSimScore ? Number(verification.similarity_score).toFixed(4) : 'N/A'}</strong>
                    <small>Scale: −1.0 to +1.0 (not %)</small>
                  </div>
                  <div className="vs-face__sim-meta">
                    <div className="vs-face__interp-block">
                      <span className="vs-face__meta-key">Similarity interpretation</span>
                      <span className={`vs-face__interp-pill is-${!hasSimScore ? 'neutral' : verification.threshold_calibrated && verification.similarity_interpretation === 'BELOW MATCH THRESHOLD' ? 'danger' : 'warning'}`}>
                        {verification.similarity_interpretation || 'NOT AVAILABLE'}
                      </span>
                    </div>
                    <div className="vs-face__kv-row">
                      <span>Model</span>
                      <strong>
                        {verification.model_name || 'N/A'}
                        {verification.model_version ? ` (${verification.model_version})` : ''}
                      </strong>
                    </div>
                    <div className="vs-face__kv-row">
                      <span>Threshold</span>
                      <strong>
                        {verification.calibration_status === 'CALIBRATED' ? 'Calibrated' : 'Uncalibrated'}
                        {verification.threshold_version ? ` · ${verification.threshold_version}` : ''}
                      </strong>
                    </div>
                  </div>
                </div>

                <p className="vs-face__explanation">{verification.assessment_explanation || verification.explanation}</p>
                {verification.probability_disclaimer && (
                  <p className="vs-face__disclaimer">{verification.probability_disclaimer}</p>
                )}
              </div>

              {/* B. LIVENESS / ANTI-SPOOFING */}
              <div className="vs-face__section">
                <div className="vs-face__section-head">
                  <h3>
                    <Eye size={14} aria-hidden="true" /> B. Liveness / Anti-Spoofing
                  </h3>
                  <span className={`vs-face__status-pill is-${livenessTone}`}>
                    <StageIcon tone={livenessTone} />
                    <span>{livenessDisplayStatus}</span>
                  </span>
                </div>

                <p className="vs-face__explanation">
                  {verification.liveness_display_explanation ||
                    verification.liveness_details?.explanation ||
                    'Liveness status unavailable.'}
                </p>

                <div className="vs-face__meta-tags">
                  <span className="vs-face__tag">
                    Input: {verification.capture_source === 'camera' ? 'Live camera frame' : 'Static uploaded image'}
                  </span>
                  <span className="vs-face__tag">
                    Model: {verification.liveness_details?.model_name || 'minifasnet_v2_2.7_80x80'}
                  </span>
                  <span className="vs-face__tag is-warn">
                    Advisory only — passive single-frame check does not prove physical presence
                  </span>
                </div>
              </div>

              {/* C. OFFICER DECISION (Strictly separate from AI assessment) */}
              <div className="vs-face__section vs-face__section--officer">
                <div className="vs-face__section-head">
                  <h3>
                    <ShieldAlert size={14} aria-hidden="true" /> C. Officer Decision
                  </h3>
                  <span className={`vs-face__status-pill is-${decisionTone}`}>
                    {formatDecisionLabel(verification.officer_review_decision)}
                  </span>
                </div>

                <p className="vs-face__disclaimer">
                  Administrative human decision only — recording a decision never alters the AI assessment or raw cosine similarity score.
                </p>

                {verification.reviewed_by_name && (
                  <div className="vs-face__reviewer-meta">
                    Recorded by <strong>{verification.reviewed_by_name}</strong> ({verification.reviewed_by_email})
                    {verification.reviewed_at ? ` · ${new Date(verification.reviewed_at).toLocaleString()}` : ''}
                  </div>
                )}

                <label className="vs-face__notes-label" htmlFor="vs-face-review-notes">
                  Review notes {requiresOverrideReason ? <span className="vs-face__req">(required for Approve / Reject override)</span> : '(optional)'}
                </label>
                <textarea
                  id="vs-face-review-notes"
                  rows={3}
                  className="vs-face__notes"
                  placeholder={
                    requiresOverrideReason
                      ? 'Provide justification for overriding an uncalibrated or inconclusive biometric result...'
                      : 'Optional officer review notes...'
                  }
                  value={reviewNotes}
                  onChange={(e) => {
                    setReviewNotes(e.target.value);
                    if (reviewError) setReviewError('');
                  }}
                />

                {reviewError && <span className="vs-face__err-note">{reviewError}</span>}
                {reviewMessage && <span className="vs-face__ok-note">{reviewMessage}</span>}

                <div className="vs-face__decision-actions">
                  <Button
                    size="sm"
                    variant="primary"
                    disabled={reviewSaving || (requiresOverrideReason && !reviewNotes.trim())}
                    onClick={() => handleOfficerReview('APPROVED')}
                  >
                    Approve
                  </Button>
                  <Button
                    size="sm"
                    variant="secondary"
                    disabled={reviewSaving}
                    onClick={() => handleOfficerReview('ESCALATED')}
                  >
                    Escalate
                  </Button>
                  <Button
                    size="sm"
                    variant="danger"
                    disabled={reviewSaving || (requiresOverrideReason && !reviewNotes.trim())}
                    onClick={() => handleOfficerReview('REJECTED')}
                  >
                    Reject
                  </Button>
                </div>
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
