import { FileText } from 'lucide-react';
import './PassportGraphic.css';

export default function PassportGraphic({
  subject,
  uploadedFile,
  activePage = null,
  zoom = 100,
  rotation = 0,
  showCropHandles = false,
  showOcrBoxes = false,
  showTamperHighlights = false,
  showHeatmap = false,
  compact = false,
}) {
  const displayTarget = activePage || uploadedFile;

  if (displayTarget?.isImage && displayTarget?.previewUrl) {
    return (
      <div className={`vs-passport-stage ${compact ? 'is-compact' : ''}`}>
        <div
          className="vs-passport-stage__transform"
          style={{ transform: `scale(${zoom / 100}) rotate(${rotation}deg)` }}
        >
          <div className="vs-passport-uploaded">
            <img
              src={displayTarget.previewUrl}
              alt={displayTarget.name || 'Uploaded identity document'}
              className="vs-passport-uploaded__img"
            />
            {showHeatmap && <div className="vs-passport-card__heatmap" aria-hidden="true" />}
            {showTamperHighlights && (
              <div className="vs-passport-card__tamper-box vs-passport-card__tamper-box--photo" />
            )}
            {showOcrBoxes && <div className="vs-crop-overlay" aria-hidden="true" />}
            {showCropHandles && <CropOverlay />}
          </div>
        </div>
      </div>
    );
  }

  if (displayTarget?.isPdf && displayTarget?.previewUrl) {
    return (
      <div className={`vs-passport-stage ${compact ? 'is-compact' : ''}`}>
        <div
          className="vs-passport-stage__transform"
          style={{ transform: `scale(${zoom / 100}) rotate(${rotation}deg)` }}
        >
          <div className="vs-passport-pdf">
            <div className="vs-passport-pdf__bar">
              <FileText size={15} aria-hidden="true" />
              <span>{displayTarget.name}</span>
              <small>{displayTarget.sizeLabel || 'PDF'}</small>
            </div>
            <iframe
              src={displayTarget.previewUrl}
              title={displayTarget.name || 'Uploaded PDF document'}
              className="vs-passport-pdf__frame"
            />
            {showHeatmap && <div className="vs-passport-card__heatmap" aria-hidden="true" />}
            {showCropHandles && <CropOverlay />}
          </div>
        </div>
      </div>
    );
  }

  const getField = (key, fallback) =>
    subject?.ocrFields?.find((f) => f.key === key)?.value || fallback;

  const fullName = getField('fullName', 'EMILY ROSE CARTER');
  const docNumber = getField('documentNumber', 'A84937261');
  const nationality = getField('nationality', 'UTO');
  const dob = getField('dateOfBirth', '14 MAR 1990');
  const gender = getField('gender', 'F');
  const expiry = getField('expiryDate', '21 OCT 2030');
  const expiryNeedsReview = subject?.ocrFields?.find((f) => f.key === 'expiryDate')?.reviewRequired;

  const nameParts = fullName.split(' ');
  const surname = nameParts.length > 1 ? nameParts[nameParts.length - 1] : fullName;
  const givenNames = nameParts.length > 1 ? nameParts.slice(0, -1).join(' ') : '';

  return (
    <div className={`vs-passport-stage ${compact ? 'is-compact' : ''}`}>
      <div
        className="vs-passport-stage__transform"
        style={{ transform: `scale(${zoom / 100}) rotate(${rotation}deg)` }}
      >
        <div className="vs-passport-card">
          <div className="vs-passport-card__guilloche" aria-hidden="true" />
          {showHeatmap && <div className="vs-passport-card__heatmap" aria-hidden="true" />}

          <div className="vs-passport-card__header">
            <span className="vs-passport-card__title">PASSPORT</span>
            <span className="vs-passport-card__chip" aria-hidden="true">
              <span />
            </span>
          </div>

          <div className="vs-passport-card__body">
            <div
              className={`vs-passport-card__photo-wrap ${
                showOcrBoxes ? 'has-ocr-cyan' : ''
              } ${showTamperHighlights ? 'has-tamper-flag' : ''}`}
            >
              <img
                src={subject?.portraitUrl || '/assets/images/emily-carter.jpg'}
                alt={`Passport photo of ${fullName}`}
                className="vs-passport-card__photo"
              />
            </div>

            <div className="vs-passport-card__fields">
              <div className="vs-passport-card__row3">
                <div>
                  <span className="lbl">Type</span>
                  <strong>P</strong>
                </div>
                <div>
                  <span className="lbl">Country</span>
                  <strong>{nationality}</strong>
                </div>
                <div className={showOcrBoxes ? 'has-ocr-cyan-box' : ''}>
                  <span className="lbl">Passport No.</span>
                  <strong>{docNumber}</strong>
                </div>
              </div>

              <div className={showOcrBoxes ? 'has-ocr-cyan-box' : ''}>
                <span className="lbl">Surname</span>
                <strong>{surname}</strong>
              </div>

              <div>
                <span className="lbl">Given Names</span>
                <strong>{givenNames || fullName}</strong>
              </div>

              <div className="vs-passport-card__row3">
                <div>
                  <span className="lbl">Date of Birth</span>
                  <strong>{dob}</strong>
                </div>
                <div>
                  <span className="lbl">Sex</span>
                  <strong>{gender}</strong>
                </div>
                <div
                  className={`${
                    showOcrBoxes && expiryNeedsReview ? 'has-ocr-warn-box' : showOcrBoxes ? 'has-ocr-cyan-box' : ''
                  } ${showTamperHighlights && expiryNeedsReview ? 'has-tamper-flag-inline' : ''}`}
                >
                  <span className="lbl">Expiry Date</span>
                  <strong>{expiry}</strong>
                </div>
              </div>
            </div>
          </div>

          <div className="vs-passport-card__stamp" aria-hidden="true">
            SAMPLE
          </div>

          <svg className="vs-passport-card__crest" viewBox="0 0 64 64" aria-hidden="true">
            <circle cx="32" cy="32" r="28" fill="none" stroke="rgba(16,42,86,0.22)" strokeWidth="1.5" strokeDasharray="3 2" />
            <circle cx="32" cy="32" r="21" fill="none" stroke="rgba(37,99,235,0.28)" strokeWidth="1.4" />
            <path d="M22 32C22 25 27 20 32 20C37 20 42 25 42 32C42 38 37 44 32 44C27 44 22 38 22 32Z" fill="rgba(37,99,235,0.12)" stroke="rgba(16,42,86,0.32)" strokeWidth="1.2" />
            <path d="M18 32H46M32 18V46" stroke="rgba(37,99,235,0.22)" strokeWidth="1" />
          </svg>

          <div className="vs-passport-card__mrz">
            <span>{subject?.rawOcrLines?.[0] || 'P<UTOCARTER<<EMILY<ROSE<<<<<<<<<<<<<<<<<'}</span>
            <span>{subject?.rawOcrLines?.[1] || `${docNumber}2${nationality}9003141${gender}3010218<<<<04`}</span>
          </div>

          {showCropHandles && <CropOverlay />}
        </div>
      </div>
    </div>
  );
}

function CropOverlay() {
  return (
    <div className="vs-crop-overlay" aria-hidden="true">
      <span className="vs-crop-dot tl" />
      <span className="vs-crop-dot tr" />
      <span className="vs-crop-dot bl" />
      <span className="vs-crop-dot br" />
    </div>
  );
}
