import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Crop,
  FileSearch,
  FileText,
  Layers,
  Maximize2,
  RotateCcw,
  RotateCw,
  ShieldCheck,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import PassportGraphic from '../../common/components/PassportGraphic/PassportGraphic';
import Button from '../../common/components/Button/Button';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import { useScreening } from '../../hooks/useScreening';
import { formatFileSize } from '../../common/scripts/common';
import { validateScreeningFile } from '../../common/scripts/validation';
import { fetchDocumentContentUrl } from '../../services/documentService';
import { IMAGE_QUALITY_CHECKS } from './DocumentPreview.js';
import './DocumentPreview.css';

export default function DocumentPreview() {
  const navigate = useNavigate();
  const pageInputRef = useRef(null);
  const {
    workflowData,
    uploadedFile,
    setUploadedFile,
    previewTransform,
    setPreviewTransform,
    addDocumentPage,
    addToast,
  } = useScreening();

  const [selectedPageIdx, setSelectedPageIdx] = useState(0);

  useEffect(() => {
    if (!uploadedFile?.documentId || uploadedFile?.previewUrl) return;
    let cancelled = false;
    fetchDocumentContentUrl(uploadedFile.documentId)
      .then((objectUrl) => {
        if (!cancelled && objectUrl) {
          setUploadedFile((prev) => (prev ? { ...prev, previewUrl: objectUrl } : prev));
        }
      })
      .catch(() => {
        // Ignore if preview stream unavailable
      });
    return () => {
      cancelled = true;
    };
  }, [uploadedFile?.documentId, uploadedFile?.previewUrl, setUploadedFile]);

  const allPages = [
    {
      name: uploadedFile?.name || workflowData.fileName,
      sizeLabel: uploadedFile?.sizeLabel || workflowData.fileSize,
      previewUrl: uploadedFile?.previewUrl || null,
      isImage: Boolean(uploadedFile?.isImage),
      isPdf: Boolean(uploadedFile?.isPdf),
    },
    ...(uploadedFile?.extraPages || []),
  ];

  const currentPage = allPages[selectedPageIdx] || allPages[0];
  const qualityScore = workflowData.qualityScore || 92;
  const strokeOffset = Math.round(201 * (1 - qualityScore / 100));

  const adjustZoom = (delta) => {
    setPreviewTransform((prev) => ({
      ...prev,
      zoom: Math.min(160, Math.max(60, prev.zoom + delta)),
    }));
  };

  const rotateBy = (deg) => {
    setPreviewTransform((prev) => ({
      ...prev,
      rotation: prev.rotation + deg,
    }));
  };

  const toggleCrop = () => {
    setPreviewTransform((prev) => {
      const next = !prev.cropped;
      addToast({
        type: 'info',
        title: next ? 'Crop Boundary Enabled' : 'Crop Boundary Cleared',
        message: next
          ? 'Document frame borders calibrated for OCR extraction.'
          : 'Restored full frame viewport.',
      });
      return { ...prev, cropped: next };
    });
  };

  const resetView = () => {
    setPreviewTransform({ zoom: 100, rotation: 0, cropped: false });
  };

  const handleAddPageFile = (event) => {
    const file = event.target.files?.[0];
    if (!file) return;
    const check = validateScreeningFile(file);
    if (!check.valid) {
      addToast({ type: 'error', title: 'Invalid Page File', message: check.error });
      return;
    }

    const isImage = file.type.startsWith('image/');
    const isPdf = file.type === 'application/pdf' || file.name.toLowerCase().endsWith('.pdf');
    const previewUrl = URL.createObjectURL(file);

    addDocumentPage({
      name: file.name,
      sizeLabel: formatFileSize(file.size),
      type: file.type,
      previewUrl,
      isImage,
      isPdf,
    });
    setSelectedPageIdx(allPages.length);
    addToast({
      type: 'success',
      title: 'Page Added',
      message: `${file.name} attached as Page ${allPages.length + 1}.`,
    });
    event.target.value = '';
  };

  return (
    <DashboardLayout
      title="Document"
      accentTitle="Preview"
      subtitle="Inspect, rotate, crop and verify upload clarity before running AI analysis."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Preview' },
      ]}
      bannerIcon={FileSearch}
    >
      <ScreeningStepper currentStep={2} />

      <div className="vs-doc-preview__grid">
        {/* Left Document Viewer */}
        <section className="vs-card vs-card--glow-purple vs-doc-preview__viewer-card">
          <div className="vs-doc-preview__head">
            <div className="vs-card-head__title">
              <FileSearch size={18} aria-hidden="true" />
              <h2>Document viewer</h2>
            </div>

            <div className="vs-doc-preview__file-meta">
              <span className="vs-file-pill">{currentPage.name}</span>
              <span className="vs-page-pill">
                Page {selectedPageIdx + 1} of {allPages.length}
              </span>
            </div>
          </div>

          <div className="vs-viewer-toolbar">
            <div className="vs-viewer-toolbar__group">
              <button
                type="button"
                className="vs-tool-btn"
                onClick={() => adjustZoom(-15)}
                aria-label="Zoom out"
              >
                <ZoomOut size={15} />
              </button>
              <span className="vs-zoom-readout">{previewTransform.zoom}%</span>
              <button
                type="button"
                className="vs-tool-btn"
                onClick={() => adjustZoom(15)}
                aria-label="Zoom in"
              >
                <ZoomIn size={15} />
              </button>
            </div>

            <div className="vs-viewer-toolbar__group">
              <button
                type="button"
                className="vs-tool-btn"
                onClick={() => rotateBy(-90)}
                aria-label="Rotate counterclockwise"
              >
                <RotateCcw size={15} />
              </button>
              <button
                type="button"
                className="vs-tool-btn"
                onClick={() => rotateBy(90)}
                aria-label="Rotate clockwise"
              >
                <RotateCw size={15} />
              </button>
            </div>

            <div className="vs-viewer-toolbar__group">
              <button
                type="button"
                className={`vs-tool-btn vs-tool-btn--label ${previewTransform.cropped ? 'is-active' : ''}`}
                onClick={toggleCrop}
              >
                <Crop size={14} aria-hidden="true" />
                <span>Crop</span>
              </button>
              <button
                type="button"
                className="vs-tool-btn vs-tool-btn--label"
                onClick={resetView}
              >
                <RotateCcw size={14} aria-hidden="true" />
                <span>Reset</span>
              </button>
              <button
                type="button"
                className="vs-tool-btn vs-tool-btn--label"
                onClick={() => setPreviewTransform((p) => ({ ...p, zoom: 100, rotation: 0 }))}
              >
                <Maximize2 size={14} aria-hidden="true" />
                <span>Fit to view</span>
              </button>
            </div>
          </div>

          <div className="vs-viewer-canvas">
            <PassportGraphic
              subject={workflowData}
              uploadedFile={uploadedFile}
              activePage={selectedPageIdx > 0 ? currentPage : null}
              zoom={previewTransform.zoom}
              rotation={previewTransform.rotation}
              showCropHandles={previewTransform.cropped}
            />
          </div>

          <div className="vs-preview-thumbs">
            {allPages.map((pg, idx) => (
              <button
                key={`${pg.name}-${idx}`}
                type="button"
                className={`vs-preview-thumb ${selectedPageIdx === idx ? 'is-active' : ''}`}
                onClick={() => setSelectedPageIdx(idx)}
              >
                {pg.isImage && pg.previewUrl ? (
                  <img src={pg.previewUrl} alt={`Page ${idx + 1} preview`} />
                ) : pg.isPdf ? (
                  <FileText size={24} aria-hidden="true" />
                ) : (
                  <img src={workflowData.portraitUrl} alt={`Page ${idx + 1} preview`} />
                )}
                <span>Page {idx + 1}</span>
              </button>
            ))}

            <input
              ref={pageInputRef}
              type="file"
              accept=".jpg,.jpeg,.png,.pdf"
              className="sr-only"
              onChange={handleAddPageFile}
            />
            <button
              type="button"
              className="vs-preview-thumb vs-preview-thumb--add"
              onClick={() => pageInputRef.current?.click()}
            >
              <span>+ Add Page</span>
            </button>
          </div>

          <p className="vs-viewer-hint">
            Use Zoom, Rotate, and Crop controls to inspect text edges before automated OCR extraction.
          </p>
        </section>

        {/* Right File Details & Quality */}
        <aside className="vs-doc-preview__side">
          <section className="vs-card vs-card--glow-blue vs-doc-preview__info-card">
            <div className="vs-card-head__title">
              <Layers size={18} aria-hidden="true" />
              <h2>File details</h2>
            </div>

            <dl className="vs-kv-list">
              <div>
                <dt>Case Reference</dt>
                <dd>{workflowData.caseId}</dd>
              </div>
              <div>
                <dt>File name</dt>
                <dd>{currentPage.name}</dd>
              </div>
              <div>
                <dt>Document type</dt>
                <dd>
                  <RiskBadge level="Passed" label={uploadedFile?.category || workflowData.documentType} />
                </dd>
              </div>
              <div>
                <dt>Screening type</dt>
                <dd>{workflowData.screeningType || 'Identity & Document Screening'}</dd>
              </div>
              <div>
                <dt>Size</dt>
                <dd>{currentPage.sizeLabel}</dd>
              </div>
              <div>
                <dt>Resolution</dt>
                <dd>{workflowData.resolution}</dd>
              </div>
              <div>
                <dt>Pages</dt>
                <dd>{allPages.length}</dd>
              </div>
              {workflowData.remarks && (
                <div>
                  <dt>Remarks</dt>
                  <dd>{workflowData.remarks}</dd>
                </div>
              )}
            </dl>
          </section>

          <section className="vs-card vs-card--glow-green vs-doc-preview__quality-card">
            <div className="vs-card-head__title">
              <ShieldCheck size={18} aria-hidden="true" />
              <h2>Image quality</h2>
            </div>

            <div className="vs-quality-row">
              <div className="vs-quality-ring" aria-label={`${qualityScore} percent image quality`}>
                <svg viewBox="0 0 80 80">
                  <circle cx="40" cy="40" r="32" className="track" />
                  <circle
                    cx="40"
                    cy="40"
                    r="32"
                    className="fill"
                    strokeDasharray="201"
                    strokeDashoffset={strokeOffset}
                  />
                </svg>
                <span>{qualityScore}%</span>
              </div>

              <ul className="vs-quality-checks">
                {IMAGE_QUALITY_CHECKS.map((item) => (
                  <li key={item.label}>
                    <CheckCircle2 size={15} aria-hidden="true" />
                    <span>{item.label}</span>
                    <strong>{item.status}</strong>
                  </li>
                ))}
              </ul>
            </div>
          </section>

          <div className="vs-doc-preview__nav-actions">
            <Button variant="secondary" onClick={() => navigate('/screening/new')}>
              <ArrowLeft size={16} aria-hidden="true" />
              <span>Back to Upload</span>
            </Button>
            <Button variant="primary" size="lg" onClick={() => navigate('/screening/ocr')}>
              <span>Continue to OCR</span>
              <ArrowRight size={16} aria-hidden="true" />
            </Button>
          </div>
        </aside>
      </div>
    </DashboardLayout>
  );
}
