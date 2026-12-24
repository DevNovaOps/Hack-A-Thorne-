import { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  BookOpen,
  Car,
  CheckCircle2,
  CloudUpload,
  FileCheck2,
  FileText,
  CreditCard,
  Layers,
  Shield,
  Stamp,
  X,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import Button from '../../common/components/Button/Button';
import { validateScreeningFile } from '../../common/scripts/validation';
import { formatFileSize } from '../../common/scripts/common';
import { useScreening } from '../../hooks/useScreening';
import { uploadDocumentFile } from '../../services/documentService';
import { startDocumentScreening } from '../../services/screeningService';
import {
  DOCUMENT_CATEGORIES,
  DOCUMENT_GUIDELINES,
  SCREENING_TYPES,
  UPLOAD_GUIDELINES,
} from './NewScreening.js';
import './NewScreening.css';

const CATEGORY_ICONS = {
  BookOpen,
  Stamp,
  CreditCard,
  Car,
  FileCheck2,
};

function readImageResolution(url) {
  return new Promise((resolve) => {
    const img = new Image();
    img.onload = () => {
      const w = img.naturalWidth || 0;
      const h = img.naturalHeight || 0;
      const quality = w >= 1200 ? 96 : w >= 720 ? 90 : 82;
      resolve({
        resolution: w && h ? `${w} x ${h} px` : 'Standard Capture',
        qualityScore: quality,
      });
    };
    img.onerror = () => resolve({ resolution: 'Standard Capture', qualityScore: 90 });
    img.src = url;
  });
}

export default function NewScreening() {
  const navigate = useNavigate();
  const fileInputRef = useRef(null);
  const {
    uploadedFile,
    setUploadedFile,
    startCustomScreening,
    updateScreeningMetadata,
    registerBackendCase,
    addToast,
  } = useScreening();

  const [dragActive, setDragActive] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(uploadedFile ? 100 : 0);
  const [fileError, setFileError] = useState('');
  const [selectedCategory, setSelectedCategory] = useState(uploadedFile?.category || 'Passport');
  const [screeningType, setScreeningType] = useState(
    uploadedFile?.screeningType || SCREENING_TYPES[0]
  );
  const [caseRef, setCaseRef] = useState(uploadedFile?.caseRef || '');
  const [userEditedCaseRef, setUserEditedCaseRef] = useState(false);
  const [remarks, setRemarks] = useState(uploadedFile?.remarks || '');
  const [continuing, setContinuing] = useState(false);

  const processSelectedFile = async (file) => {
    setFileError('');
    const check = validateScreeningFile(file);
    if (!check.valid) {
      setFileError(check.error);
      addToast({ type: 'error', title: 'Invalid File', message: check.error });
      return;
    }

    setUploadProgress(25);
    const isImage = file.type.startsWith('image/');
    const isPdf = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');
    const previewUrl = URL.createObjectURL(file);

    const imageMeta = isImage
      ? await readImageResolution(previewUrl)
      : { resolution: 'PDF Vector / Embedded Scan', qualityScore: 94 };

    try {
      const uploadedDoc = await uploadDocumentFile(file, {
        documentType: selectedCategory,
      });
      setUploadProgress(100);

      const fileMeta = {
        documentId: uploadedDoc?.id || null,
        backendContentUrl: uploadedDoc?.contentUrl || null,
        screeningId: null,
        name: uploadedDoc?.fileName || file.name,
        sizeLabel: uploadedDoc?.sizeLabel || formatFileSize(file.size),
        type: uploadedDoc?.mimeType || file.type || (isPdf ? 'application/pdf' : 'image/jpeg'),
        previewUrl,
        isImage,
        isPdf,
        isCustomFile: true,
        resolution: imageMeta.resolution,
        qualityScore: imageMeta.qualityScore,
        category: selectedCategory,
        caseRef: '',
        screeningType,
        remarks,
        extraPages: [],
      };

      const customCaseId = startCustomScreening({
        fileMeta,
        screeningType,
        caseRef: userEditedCaseRef ? caseRef : '',
        remarks,
      });
      setCaseRef(customCaseId);
      setUserEditedCaseRef(false);

      addToast({
        type: 'success',
        title: 'Document Ready',
        message: customCaseId
          ? `${file.name} (${formatFileSize(file.size)}) staged under case ${customCaseId}.`
          : `${file.name} (${formatFileSize(file.size)}) uploaded and ready. Continue to Preview to create the case.`,
      });
    } catch (err) {
      setUploadProgress(0);
      setFileError(err.message || 'Unable to stage document upload.');
    }
  };

  const handleCategoryChange = (category) => {
    setSelectedCategory(category);
    setUploadedFile((prev) =>
      prev
        ? {
            ...prev,
            category,
          }
        : prev
    );
  };

  const handleDrop = (event) => {
    event.preventDefault();
    setDragActive(false);
    const droppedFile = event.dataTransfer?.files?.[0];
    if (droppedFile) {
      processSelectedFile(droppedFile);
    }
  };

  const handleClearFile = () => {
    setUploadedFile(null);
    setUploadProgress(0);
    setFileError('');
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const handleContinue = async () => {
    if (!uploadedFile?.documentId) {
      setFileError('Please upload a valid identity document before continuing.');
      return;
    }

    try {
      setContinuing(true);
      let nextCaseRef = caseRef;
      if (!uploadedFile?.screeningId) {
        const createdCase = await startDocumentScreening({
          documentId: uploadedFile.documentId,
          fileName: uploadedFile.name,
          category: uploadedFile.category || selectedCategory,
          caseRef: userEditedCaseRef ? caseRef : '',
          screeningType,
          remarks,
        });
        if (createdCase?.id) {
          nextCaseRef = createdCase.id;
          setCaseRef(createdCase.id);
          registerBackendCase(createdCase);
          setUploadedFile((prev) =>
            prev ? { ...prev, screeningId: createdCase.backendId, caseRef: createdCase.id } : prev
          );
        }
      }
      updateScreeningMetadata({ caseRef: nextCaseRef, screeningType, remarks });
      navigate('/screening/preview');
    } catch (err) {
      setFileError(err.message || 'Failed to start screening session.');
    } finally {
      setContinuing(false);
    }
  };

  const activeCategory = uploadedFile?.category || selectedCategory;
  const activeCategoryMeta =
    DOCUMENT_CATEGORIES.find((cat) => cat.id === activeCategory) || DOCUMENT_CATEGORIES[0];
  const ActiveGuideIcon = CATEGORY_ICONS[activeCategoryMeta.icon] || BookOpen;
  const activeGuide = DOCUMENT_GUIDELINES[activeCategory] || {
    badgeLabel: activeCategory.toUpperCase(),
    title: `${activeCategory} guidelines`,
    tips: UPLOAD_GUIDELINES,
  };

  return (
    <DashboardLayout
      title="New"
      accentTitle="Screening"
      subtitle="Upload an identity document to begin a screening case."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'New Screening' },
      ]}
      bannerIcon={CloudUpload}
    >
      <ScreeningStepper currentStep={1} />

      <div className="vs-new-screening__grid">
        {/* Left Upload Panel */}
        <section className="vs-card vs-card--glow-blue vs-new-screening__upload-card">
          <div className="vs-card-head">
            <div className="vs-card-head__title">
              <FileText size={18} aria-hidden="true" />
              <h2>Document upload</h2>
            </div>
          </div>

          <div className="vs-doc-categories">
            <span className="vs-doc-categories__label">Document type</span>
            <div className="vs-doc-categories__row">
              {DOCUMENT_CATEGORIES.map((cat) => {
                const Icon = CATEGORY_ICONS[cat.icon] || BookOpen;
                const active = activeCategory === cat.id;
                return (
                  <button
                    key={cat.id}
                    type="button"
                    className={`vs-doc-cat-btn ${active ? 'is-active' : ''}`}
                    onClick={() => handleCategoryChange(cat.id)}
                  >
                    <Icon size={17} aria-hidden="true" />
                    <span>{cat.label}</span>
                  </button>
                );
              })}
            </div>
          </div>

          <div
            className={`vs-dropzone ${dragActive ? 'is-drag-active' : ''}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept=".jpg,.jpeg,.png,.pdf"
              className="sr-only"
              onChange={(e) => {
                const selected = e.target.files?.[0];
                if (selected) processSelectedFile(selected);
              }}
            />
            <CloudUpload size={40} className="vs-dropzone__icon" aria-hidden="true" />
            <h3>Drag and drop your document here</h3>
            <span className="vs-dropzone__or">or</span>
            <Button
              variant="secondary"
              onClick={() => fileInputRef.current?.click()}
            >
              Browse files
            </Button>
            <p className="vs-dropzone__meta">JPG, JPEG, PNG or PDF • Up to 10 MB</p>
          </div>

          {fileError && (
            <div className="vs-upload-error" role="alert">
              {fileError}
            </div>
          )}

          {uploadedFile && (
            <div className="vs-uploaded-row">
              <div className="vs-uploaded-row__file">
                <span className="vs-uploaded-row__badge">
                  {uploadedFile.name.split('.').pop()?.toUpperCase()}
                </span>
                <div>
                  <strong>{uploadedFile.name}</strong>
                  <span>{uploadedFile.sizeLabel}</span>
                </div>
              </div>

              <div className="vs-uploaded-row__progress">
                <CheckCircle2 size={16} className="ok" aria-hidden="true" />
                <div className="vs-uploaded-row__bar">
                  <div style={{ width: `${uploadProgress}%` }} />
                </div>
                <span>{uploadProgress}%</span>
              </div>

              <button
                type="button"
                className="vs-uploaded-row__remove"
                onClick={handleClearFile}
                aria-label="Remove uploaded file"
              >
                <X size={16} aria-hidden="true" />
              </button>
            </div>
          )}
        </section>

        {/* Right Guidelines & Case Details Panel */}
        <aside className="vs-new-screening__side">
          <section className="vs-card vs-card--glow-purple vs-new-screening__guide-card">
            <div className="vs-card-head__title">
              <Layers size={18} aria-hidden="true" />
              <h2>{activeGuide.title}</h2>
            </div>

            <div className="vs-guide-content">
              <div className="vs-guide-passport-icon" aria-hidden="true">
                <ActiveGuideIcon size={34} />
                <span>{activeGuide.badgeLabel}</span>
              </div>
              <ul className="vs-guide-list">
                {activeGuide.tips.map((item) => (
                  <li key={item}>
                    <CheckCircle2 size={15} aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          </section>

          <section className="vs-card vs-new-screening__meta-card">
            <div className="vs-card-head__title">
              <Shield size={18} aria-hidden="true" />
              <h2>Screening details</h2>
            </div>

            <div className="vs-new-screening__form">
              <label className="vs-field">
                <span className="vs-field__label">Case Reference (Optional)</span>
                <input
                  type="text"
                  className="vs-field__input"
                  value={caseRef}
                  onChange={(e) => {
                    setCaseRef(e.target.value);
                    setUserEditedCaseRef(true);
                  }}
                  placeholder="e.g., CS-2025-0142"
                />
              </label>

              <label className="vs-field">
                <span className="vs-field__label">Screening Type *</span>
                <select
                  className="vs-field__input"
                  value={screeningType}
                  onChange={(e) => setScreeningType(e.target.value)}
                >
                  {SCREENING_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {type}
                    </option>
                  ))}
                </select>
              </label>

              <label className="vs-field">
                <span className="vs-field__label">Remarks (Optional)</span>
                <textarea
                  rows={2}
                  className="vs-textarea"
                  value={remarks}
                  onChange={(e) => setRemarks(e.target.value)}
                  placeholder="Add checkpoint observations..."
                />
              </label>
            </div>
          </section>

          <div className="vs-new-screening__actions">
            <Button variant="secondary" onClick={() => navigate('/dashboard')}>
              Cancel
            </Button>
            <Button variant="primary" size="lg" onClick={handleContinue} disabled={continuing}>
              <span>{continuing ? 'Initializing...' : 'Continue to Preview'}</span>
              <ArrowRight size={17} aria-hidden="true" />
            </Button>
          </div>
        </aside>
      </div>
    </DashboardLayout>
  );
}
