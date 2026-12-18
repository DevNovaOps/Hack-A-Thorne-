import { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowLeftRight,
  ArrowRight,
  Camera,
  CheckCircle2,
  FileText,
  Upload,
  UserCheck,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import { useScreening } from '../../hooks/useScreening';
import { triggerPrintPdf } from '../../common/scripts/common';
import { FACE_LANDMARK_POINTS } from './FaceVerification.js';
import './FaceVerification.css';

export default function FaceVerification() {
  const navigate = useNavigate();
  const uploadInputRef = useRef(null);
  const videoRef = useRef(null);
  const streamRef = useRef(null);

  const { workflowData, updateLiveCapture, addToast } = useScreening();
  const [showLandmarks, setShowLandmarks] = useState(true);
  const [cameraModalOpen, setCameraModalOpen] = useState(false);

  const face = workflowData.faceVerification;

  const stopCameraStream = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => stopCameraStream();
  }, [stopCameraStream]);

  const handlePhotoUpload = (event) => {
    const file = event.target.files?.[0];
    if (!file || !file.type.startsWith('image/')) {
      addToast({ type: 'error', title: 'Invalid Image', message: 'Select a JPG or PNG portrait.' });
      return;
    }
    const url = URL.createObjectURL(file);
    updateLiveCapture(url, { fromCapture: true, isWebcam: false });
    addToast({ type: 'success', title: 'Live Portrait Updated', message: `Loaded ${file.name} for comparison.` });
    event.target.value = '';
  };

  const handleOpenCamera = async () => {
    if (!navigator.mediaDevices?.getUserMedia) {
      updateLiveCapture(workflowData.portraitUrl, { fromCapture: true, isWebcam: false });
      addToast({
        type: 'info',
        title: 'Checkpoint Camera Capture',
        message: 'Browser webcam unavailable; loaded checkpoint demo frame.',
      });
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: 'user', width: { ideal: 640 }, height: { ideal: 480 } },
        audio: false,
      });
      streamRef.current = stream;
      setCameraModalOpen(true);
      requestAnimationFrame(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
        }
      });
    } catch {
      updateLiveCapture(workflowData.portraitUrl, { fromCapture: true, isWebcam: false });
      addToast({
        type: 'info',
        title: 'Checkpoint Camera Simulation',
        message: 'Camera access was unavailable; loaded checkpoint demo capture.',
      });
    }
  };

  const handleSnapWebcamFrame = () => {
    const video = videoRef.current;
    if (!video || !video.videoWidth) return;

    const canvas = document.createElement('canvas');
    canvas.width = video.videoWidth;
    canvas.height = video.videoHeight;
    const ctx = canvas.getContext('2d');
    if (ctx) {
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      const dataUrl = canvas.toDataURL('image/jpeg', 0.92);
      updateLiveCapture(dataUrl, { fromCapture: true, isWebcam: true });
      addToast({
        type: 'success',
        title: 'Live Photo Captured',
        message: 'Webcam frame captured and aligned for comparison.',
      });
    }
    stopCameraStream();
    setCameraModalOpen(false);
  };

  const handleCloseCameraModal = () => {
    stopCameraStream();
    setCameraModalOpen(false);
  };

  return (
    <DashboardLayout
      title="Face"
      accentTitle="Verification"
      subtitle="Compare the document portrait with the presented individual photograph."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Face Verification' },
      ]}
      bannerIcon={UserCheck}
      headerActions={
        <Button variant="secondary" size="sm" onClick={triggerPrintPdf}>
          <FileText size={14} aria-hidden="true" />
          <span>Export Report</span>
        </Button>
      }
    >
      <ScreeningStepper currentStep={3} showSubTabs />

      <div className="vs-face__grid">
        {/* Left Side-by-side Portrait Comparison */}
        <section className="vs-card vs-card--glow-blue vs-face__compare-card">
          <div className="vs-card-head">
            <div className="vs-card-head__title">
              <UserCheck size={18} aria-hidden="true" />
              <h2>Photo comparison</h2>
            </div>
            <span className="vs-face__tag">68-Point Landmark Mesh</span>
          </div>

          <div className="vs-face__dual">
            {/* Document Portrait */}
            <div className="vs-face__portrait-box">
              <span className="vs-face__label">Document photograph</span>
              <div className="vs-face__frame">
                <img
                  src={workflowData.portraitUrl}
                  alt="Extracted document portrait"
                  className="vs-face__img"
                />
                {showLandmarks && <LandmarkOverlay />}
              </div>
              <span className="vs-face__caption">Extracted from document</span>
            </div>

            <div className="vs-face__swap" aria-hidden="true">
              <ArrowLeftRight size={22} />
            </div>

            {/* Presented Portrait */}
            <div className="vs-face__portrait-box">
              <span className="vs-face__label">Presented photograph</span>
              <div className="vs-face__frame">
                <img
                  src={workflowData.liveCaptureUrl || workflowData.portraitUrl}
                  alt="Presented person live portrait"
                  className="vs-face__img"
                />
                <span className="vs-face__live-pill">Live</span>
                {showLandmarks && <LandmarkOverlay />}
              </div>
              <div className="vs-face__capture-actions">
                <input
                  ref={uploadInputRef}
                  type="file"
                  accept=".jpg,.jpeg,.png"
                  className="sr-only"
                  onChange={handlePhotoUpload}
                />
                <Button variant="secondary" size="sm" onClick={handleOpenCamera}>
                  <Camera size={14} aria-hidden="true" />
                  <span>Capture photo</span>
                </Button>
                <Button variant="secondary" size="sm" onClick={() => uploadInputRef.current?.click()}>
                  <Upload size={14} aria-hidden="true" />
                  <span>Upload photo</span>
                </Button>
              </div>
            </div>
          </div>

          <label className="vs-toggle-check">
            <input
              type="checkbox"
              checked={showLandmarks}
              onChange={(e) => setShowLandmarks(e.target.checked)}
            />
            <span>Show facial landmarks &amp; alignment mesh</span>
          </label>
        </section>

        {/* Right Similarity & Checks */}
        <section className="vs-card vs-card--glow-purple vs-face__result-card">
          <div className="vs-card-head">
            <div className="vs-card-head__title">
              <UserCheck size={18} aria-hidden="true" />
              <h2>Similarity result</h2>
            </div>
            <RiskBadge level={face.verdict} label={`Match: ${face.similarity}%`} />
          </div>

          <div className="vs-face__score-band">
            <div className="vs-face__ring" aria-label={`${face.similarity}% similarity`}>
              <svg viewBox="0 0 100 100">
                <circle cx="50" cy="50" r="40" className="track" />
                <circle
                  cx="50"
                  cy="50"
                  r="40"
                  className="fill"
                  strokeDasharray="251.3"
                  strokeDashoffset={251.3 * (1 - face.similarity / 100)}
                />
              </svg>
              <div>
                <strong>{face.similarity}%</strong>
                <span>{face.verdict}</span>
              </div>
            </div>

            <div className="vs-face__verdict-copy">
              <RiskBadge level={face.verdict === 'Matched' ? 'Passed' : 'Review'} label={face.verdict === 'Matched' ? 'Match suggested' : 'Review suggested'} />
              <p>Illustrative biometric similarity score (demo). Confirm visual likeness during officer review.</p>
            </div>
          </div>

          <div className="vs-face__checks-box">
            <h3>Verification &amp; image quality checks</h3>
            <ul className="vs-face__checks-list">
              <li>
                <CheckCircle2 size={15} className="ok" aria-hidden="true" />
                <span>Facial landmarks aligned ({face.landmarksCount} points)</span>
                <strong>Passed</strong>
              </li>
              <li>
                <CheckCircle2 size={15} className="ok" aria-hidden="true" />
                <span>Liveness (Anti-Spoofing)</span>
                <strong>{face.liveness}</strong>
              </li>
              <li>
                <CheckCircle2 size={15} className="ok" aria-hidden="true" />
                <span>Image quality &amp; clarity</span>
                <strong>{face.quality}</strong>
              </li>
              <li>
                <CheckCircle2 size={15} className="ok" aria-hidden="true" />
                <span>Identity consistency</span>
                <strong>{face.consistency}</strong>
              </li>
            </ul>
          </div>

          <div className="vs-status-banner is-warn">
            <AlertTriangle size={18} aria-hidden="true" />
            <div>
              <strong>Officer confirmation required</strong>
              <p>A similarity score alone does not establish final legal identity.</p>
            </div>
          </div>
        </section>
      </div>

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/tampering')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Tampering</span>
        </Button>
        <Button variant="primary" size="lg" onClick={() => navigate('/screening/risk-assessment')}>
          <span>Continue to Risk Assessment</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>

      <Modal
        isOpen={cameraModalOpen}
        onClose={handleCloseCameraModal}
        title="Checkpoint Camera Capture"
        subtitle="Position the subject within the frame and capture a live comparison photo"
        maxWidth="520px"
      >
        <div className="vs-face__cam-modal">
          <video ref={videoRef} playsInline muted className="vs-face__cam-video" />
          <div className="vs-modal-actions">
            <Button variant="secondary" onClick={handleCloseCameraModal}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleSnapWebcamFrame}>
              <Camera size={15} aria-hidden="true" />
              <span>Capture Frame</span>
            </Button>
          </div>
        </div>
      </Modal>
    </DashboardLayout>
  );
}

function LandmarkOverlay() {
  return (
    <svg viewBox="0 0 100 100" className="vs-face__landmarks" aria-hidden="true">
      <path d="M14 24V14H24M76 14H86V24M14 76V86H24M76 86H86V76" fill="none" stroke="#00D9FF" strokeWidth="2.2" strokeLinecap="round" />
      <path d="M30 46 Q31 72 50 83 Q69 72 70 46" fill="none" stroke="#22C985" strokeWidth="1.1" strokeOpacity="0.85" />
      <path d="M32 36 Q38 33 44 36M56 36 Q62 33 68 36" fill="none" stroke="#22C985" strokeWidth="1.1" />
      <ellipse cx="38" cy="41" rx="5" ry="2.6" fill="none" stroke="#22C985" strokeWidth="1.1" />
      <ellipse cx="62" cy="41" rx="5" ry="2.6" fill="none" stroke="#22C985" strokeWidth="1.1" />
      <path d="M50 40 V54 M45 55 Q50 58 55 55" fill="none" stroke="#22C985" strokeWidth="1.1" />
      <path d="M40 66 Q50 63 60 66 Q50 72 40 66 Z" fill="none" stroke="#22C985" strokeWidth="1.1" />
      {FACE_LANDMARK_POINTS.map((pt, i) => (
        <circle key={i} cx={pt.x} cy={pt.y} r="1.7" fill="#22C985" stroke="#FFFFFF" strokeWidth="0.6" />
      ))}
    </svg>
  );
}
