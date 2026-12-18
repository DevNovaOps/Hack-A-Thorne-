import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Download,
  Edit3,
  FileText,
  Layers,
  RefreshCw,
  Save,
  ScanText,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import PassportGraphic from '../../common/components/PassportGraphic/PassportGraphic';
import Button from '../../common/components/Button/Button';
import LoadingAnimation from '../../common/components/LoadingAnimation/LoadingAnimation';
import { useScreening } from '../../hooks/useScreening';
import { downloadJson, triggerPrintPdf } from '../../common/scripts/common';
import { computeAverageConfidence } from './OCRResults.js';
import './OCRResults.css';

export default function OCRResults() {
  const navigate = useNavigate();
  const {
    workflowData,
    uploadedFile,
    runOcrForDocument,
    updateOcrField,
    persistEditedOcrFields,
    addToast,
  } = useScreening();

  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [loading, setLoading] = useState(false);
  const [ocrError, setOcrError] = useState('');
  const [rawExpanded, setRawExpanded] = useState(true);
  const [zoom, setZoom] = useState(100);
  const [languageHint, setLanguageHint] = useState('auto');
  const [translateRequested, setTranslateRequested] = useState(false);
  const [showTranslit, setShowTranslit] = useState(false);

  const documentId = uploadedFile?.documentId || workflowData.id;

  const executeOcr = useCallback(
    async ({ force = false, language = languageHint, translate = translateRequested } = {}) => {
      if (!documentId) return;
      try {
        setLoading(true);
        setOcrError('');
        await runOcrForDocument(documentId, { force, language, translate });
      } catch (err) {
        setOcrError(err?.message || 'OCR processing failed for this document.');
      } finally {
        setLoading(false);
      }
    },
    [documentId, languageHint, translateRequested, runOcrForDocument]
  );

  useEffect(() => {
    if (documentId && workflowData.ocrFields.length === 0 && !workflowData.ocrMeta) {
      executeOcr({ force: false });
    }
  }, [documentId, workflowData.ocrFields.length, workflowData.ocrMeta, executeOcr]);

  const avgConfidence =
    workflowData.ocrMeta?.averageConfidence ?? computeAverageConfidence(workflowData.ocrFields);
  const mrz = workflowData.mrzData;
  const isAadhaarDoc =
    workflowData.ocrMeta?.documentSubtype === 'AADHAAR' ||
    workflowData.ocrMeta?.detectedDocumentType === 'AADHAAR';
  const langLabel =
    workflowData.ocrMeta?.detectedLanguages?.length > 0
      ? workflowData.ocrMeta.detectedLanguages.join(' + ')
      : workflowData.ocrMeta?.detectedLanguageName || 'Unknown';
  const scriptLabel =
    workflowData.ocrMeta?.detectedScripts?.length > 0
      ? workflowData.ocrMeta.detectedScripts.join(' + ')
      : workflowData.ocrMeta?.detectedScript || 'UNKNOWN';

  const handleToggleEdit = async () => {
    if (editing) {
      if (documentId) {
        try {
          setSaving(true);
          await persistEditedOcrFields(documentId, workflowData.ocrFields);
          addToast({
            type: 'success',
            title: 'OCR Fields Saved',
            message: 'Updated fields persisted to database.',
          });
        } catch (err) {
          addToast({
            type: 'error',
            title: 'Save Failed',
            message: err?.message || 'Could not save field edits.',
          });
          return;
        } finally {
          setSaving(false);
        }
      }
    }
    setEditing((p) => !p);
  };

  if (!documentId) {
    return (
      <DashboardLayout
        title="OCR"
        accentTitle="Results"
        subtitle="Review extracted document information and edit uncertain fields."
        breadcrumbs={[
          { label: 'Workspace', path: '/dashboard' },
          { label: 'Screening', path: '/screening/new' },
          { label: 'OCR Results' },
        ]}
        bannerIcon={ScanText}
      >
        <ScreeningStepper currentStep={3} />
        <section className="vs-card" style={{ padding: '28px', textAlign: 'center' }}>
          <h2>No Document Staged for OCR</h2>
          <p style={{ color: 'var(--secondary-text)', margin: '10px 0 20px' }}>
            Upload an identity document in Step 1 to run real OCR extraction.
          </p>
          <Button variant="primary" onClick={() => navigate('/screening/new')}>
            <span>Go to New Screening</span>
          </Button>
        </section>
      </DashboardLayout>
    );
  }

  return (
    <DashboardLayout
      title="OCR"
      accentTitle="Results"
      subtitle="Review extracted document information and edit uncertain fields."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'OCR Results' },
      ]}
      bannerIcon={ScanText}
      headerActions={
        <>
          <select
            aria-label="OCR language"
            value={languageHint}
            onChange={(e) => setLanguageHint(e.target.value)}
            disabled={loading}
            style={{
              height: '32px',
              padding: '0 8px',
              borderRadius: '8px',
              border: '1px solid var(--border-color)',
              background: 'var(--card-surface-alt)',
              color: 'var(--primary-text)',
              fontSize: '0.78rem',
            }}
          >
            <option value="auto">Auto-detect</option>
            <option value="en">English</option>
            <option value="hi">Hindi (हिन्दी)</option>
            <option value="gu">Gujarati (ગુજરાતી)</option>
            <option value="ar">Arabic (العربية)</option>
            <option value="fr">French (Français)</option>
            <option value="es">Spanish (Español)</option>
            <option value="de">German (Deutsch)</option>
            <option value="zh">Chinese (中文)</option>
            <option value="ja">Japanese (日本語)</option>
            <option value="ru">Russian (Русский)</option>
          </select>
          <Button
            variant={translateRequested ? 'primary' : 'secondary'}
            size="sm"
            onClick={() => {
              const next = !translateRequested;
              setTranslateRequested(next);
              executeOcr({ force: true, language: languageHint, translate: next });
            }}
            disabled={loading}
          >
            <span>{translateRequested ? 'Translated' : 'Translate'}</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => executeOcr({ force: true })}
            disabled={loading}
          >
            <RefreshCw size={14} aria-hidden="true" />
            <span>{loading ? 'Processing...' : 'Re-run OCR'}</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => downloadJson(workflowData.ocrFields, `${workflowData.caseId || 'document'}-ocr.json`)}
            disabled={workflowData.ocrFields.length === 0}
          >
            <Download size={14} aria-hidden="true" />
            <span>Download JSON</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={triggerPrintPdf}>
            <FileText size={14} aria-hidden="true" />
            <span>Download PDF</span>
          </Button>
        </>
      }
    >
      <ScreeningStepper currentStep={3} />

      {loading ? (
        <section className="vs-card" style={{ padding: '40px', display: 'grid', placeItems: 'center' }}>
          <LoadingAnimation label="Running OpenCV preprocessing & RapidOCR extraction..." />
        </section>
      ) : ocrError ? (
        <section className="vs-card" style={{ padding: '28px' }}>
          <div className="vs-auth-alert is-error" role="alert" style={{ marginBottom: '16px' }}>
            {ocrError}
          </div>
          <Button variant="primary" onClick={() => executeOcr({ force: true })}>
            <RefreshCw size={15} aria-hidden="true" />
            <span>Retry OCR Processing</span>
          </Button>
        </section>
      ) : (
        <div className="vs-ocr__grid">
          {/* Left Document Regions + Raw Extracted Text */}
          <section className="vs-card vs-card--glow-blue vs-ocr__regions-card">
            <div className="vs-card-head">
              <div className="vs-card-head__title">
                <ScanText size={18} aria-hidden="true" />
                <h2>Document regions</h2>
              </div>
              <div className="vs-ocr__zoom-bar">
                <button type="button" onClick={() => setZoom((z) => Math.max(70, z - 15))}>-</button>
                <span>{zoom}%</span>
                <button type="button" onClick={() => setZoom((z) => Math.min(130, z + 15))}>+</button>
              </div>
            </div>

            <div className="vs-ocr__canvas">
              <PassportGraphic
                subject={workflowData}
                uploadedFile={uploadedFile}
                zoom={zoom}
                showOcrBoxes
              />
            </div>

            <div className="vs-ocr__legend">
              <span><i className="dot cyan" /> Extracted region</span>
              <span><i className="dot warn" /> Review required</span>
            </div>

            <div className="vs-ocr__raw-box">
              <button
                type="button"
                className="vs-ocr__raw-toggle"
                onClick={() => setRawExpanded((p) => !p)}
                aria-expanded={rawExpanded}
              >
                <span>
                  {isAadhaarDoc
                    ? `Extracted raw text (${workflowData.rawOcrLines.length} lines)`
                    : `Extracted raw text & MRZ (${workflowData.rawOcrLines.length} lines)`}
                </span>
                {rawExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
              </button>
              {rawExpanded && (
                <pre
                  className="vs-ocr__raw-pre"
                  dir={workflowData.ocrMeta?.isRtl ? 'rtl' : 'auto'}
                  style={workflowData.ocrMeta?.isRtl ? { textAlign: 'right' } : undefined}
                >
                  {workflowData.rawOcrLines.length > 0
                    ? workflowData.rawOcrLines.join('\n')
                    : 'No readable text lines were detected on this document.'}
                </pre>
              )}
            </div>

            {!isAadhaarDoc && mrz?.detected && (
              <div className="vs-ocr__raw-box" style={{ marginTop: '12px' }}>
                <div className="vs-ocr__raw-toggle" style={{ cursor: 'default' }}>
                  <span>
                    MRZ Parsed ({mrz.format || 'Detected'}) • Check Digits:{' '}
                    {(mrz.valid ?? mrz.check_digits?.all_valid) ? 'Consistent' : 'Inconsistent / Review'}
                  </span>
                </div>
                <pre className="vs-ocr__raw-pre">
                  {(mrz.raw_lines || []).join('\n')}
                </pre>
                {Array.isArray(mrz.checks) && mrz.checks.length > 0 && (
                  <div style={{ padding: '8px 12px', display: 'flex', flexWrap: 'wrap', gap: '8px', fontSize: '12px' }}>
                    {mrz.checks.map((chk) => (
                      <span
                        key={chk.field}
                        style={{
                          padding: '3px 8px',
                          borderRadius: '6px',
                          background: chk.status === 'PASS' ? 'rgba(16, 185, 129, 0.12)' : 'rgba(239, 68, 68, 0.14)',
                          color: chk.status === 'PASS' ? 'var(--accent-green, #34d399)' : 'var(--accent-red, #f87171)',
                        }}
                      >
                        {chk.field}: {chk.status}
                        {chk.status !== 'PASS' && chk.expected ? ` (expected ${chk.expected}, got ${chk.actual || '—'})` : ''}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </section>

          {/* Right Extracted Information Table */}
          <section className="vs-card vs-card--glow-purple vs-ocr__info-card">
            <div className="vs-ocr__status-banner">
              <div className="vs-ocr__status-left">
                <CheckCircle2 size={20} className="ok" aria-hidden="true" />
                <div>
                  <strong>
                    OCR Status: {workflowData.ocrMeta?.status || 'COMPLETED'} (
                    {workflowData.ocrMeta?.engineName || 'Hybrid OCR'}
                    {workflowData.ocrMeta?.modelVersion ? ` • ${workflowData.ocrMeta.modelVersion}` : ''})
                  </strong>
                  <span>
                    {workflowData.ocrFields.filter((f) => f.value).length} of {workflowData.ocrFields.length} fields detected
                    {avgConfidence !== null && avgConfidence !== undefined ? ` • OCR conf: ${avgConfidence}%` : ''}
                    {workflowData.ocrMeta?.fieldExtractionConfidence !== null &&
                    workflowData.ocrMeta?.fieldExtractionConfidence !== undefined
                      ? ` • Field conf: ${workflowData.ocrMeta.fieldExtractionConfidence}%`
                      : ''}
                    {workflowData.ocrMeta?.classificationStatus === 'NEEDS_REVIEW'
                      ? ` • Class: NEEDS_REVIEW${workflowData.ocrMeta?.classificationConfidence ? ` (${workflowData.ocrMeta.classificationConfidence}%)` : ''}`
                      : workflowData.ocrMeta?.detectedDocumentType
                        ? ` • Class: ${workflowData.ocrMeta.documentSubtype || workflowData.ocrMeta.detectedDocumentType}${workflowData.ocrMeta?.classificationConfidence ? ` (${workflowData.ocrMeta.classificationConfidence}%)` : ''}`
                        : ''}
                  </span>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '6px', fontSize: '12px' }}>
                    <span className="vs-ocr__demo-tag">
                      Lang: {langLabel}
                      {workflowData.ocrMeta?.languageConfidence ? ` (${workflowData.ocrMeta.languageConfidence}%)` : ''}
                      {workflowData.ocrMeta?.isMixedLanguage ? ' • Mixed' : ''}
                    </span>
                    <span className="vs-ocr__demo-tag">
                      Script: {scriptLabel}
                      {workflowData.ocrMeta?.isRtl ? ' (RTL)' : ''}
                    </span>
                  </div>
                </div>
              </div>
              <span className="vs-ocr__demo-tag">
                {workflowData.ocrMeta?.durationMs ? `${workflowData.ocrMeta.durationMs} ms` : 'Live OCR'}
              </span>
            </div>

            <div className="vs-card-head">
              <div className="vs-card-head__title">
                <Layers size={18} aria-hidden="true" />
                <h2>Extracted information</h2>
              </div>

              <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
                {workflowData.ocrFields.some((f) => f.transliteratedValue) && (
                  <Button
                    variant={showTranslit ? 'primary' : 'secondary'}
                    size="sm"
                    onClick={() => setShowTranslit((v) => !v)}
                  >
                    <span>{showTranslit ? 'Hide Transliteration' : 'Show Transliteration'}</span>
                  </Button>
                )}
                <Button
                  variant={editing ? 'primary' : 'secondary'}
                  size="sm"
                  onClick={handleToggleEdit}
                  disabled={saving || workflowData.ocrFields.length === 0}
                >
                  {editing ? <Save size={14} aria-hidden="true" /> : <Edit3 size={14} aria-hidden="true" />}
                  <span>{saving ? 'Saving...' : editing ? 'Save edits' : 'Edit fields'}</span>
                </Button>
              </div>
            </div>

            <div className="vs-ocr__fields-table">
              <div className="vs-ocr__fields-head">
                <span>Field</span>
                <span>Extracted Value</span>
                <span>Field Confidence</span>
              </div>

              {workflowData.ocrFields.length === 0 ? (
                <div style={{ padding: '20px', color: 'var(--secondary-text)' }}>
                  No structured fields extracted yet.
                </div>
              ) : (
                workflowData.ocrFields.map((field) => {
                  const conf = field.fieldConfidence ?? field.confidence;
                  const isWarn = typeof conf === 'number' && conf < 80;
                  const missing = !field.value;
                  return (
                    <div
                      key={field.key}
                      className={`vs-ocr__field-row ${field.reviewRequired ? 'is-review' : ''}`}
                    >
                      <span className="vs-ocr__field-label">
                        {field.label}
                        {field.reviewRequired && (
                          <AlertTriangle size={14} className="warn" aria-label="Review required" />
                        )}
                      </span>

                      <div className="vs-ocr__field-val">
                        {editing ? (
                          <input
                            type="text"
                            className="vs-ocr__edit-input"
                            value={field.value}
                            onChange={(e) => updateOcrField(field.key, e.target.value)}
                            aria-label={field.label}
                          />
                        ) : (
                          <div>
                            <span className={missing ? 'muted' : ''} dir="auto">
                              {field.value || 'NOT_DETECTED'}
                            </span>
                            {(showTranslit && field.transliteratedValue) || field.translatedValue ? (
                              <div style={{ fontSize: '11px', color: 'var(--secondary-text)', marginTop: '2px' }}>
                                {showTranslit && field.transliteratedValue && (
                                  <span>Translit: {field.transliteratedValue}</span>
                                )}
                                {showTranslit && field.transliteratedValue && field.translatedValue && ' • '}
                                {field.translatedValue && <span>Translated: {field.translatedValue}</span>}
                              </div>
                            ) : null}
                          </div>
                        )}
                      </div>

                      <div className="vs-ocr__conf-cell">
                        {typeof conf === 'number' ? (
                          <>
                            <div className="vs-ocr__bar">
                              <div
                                className={isWarn ? 'is-warn' : 'is-ok'}
                                style={{ width: `${conf}%` }}
                              />
                            </div>
                            <span className={isWarn ? 'warn' : 'ok'}>{conf}%</span>
                          </>
                        ) : (
                          <span className="muted">{field.extractionStatus || '—'}</span>
                        )}
                      </div>
                    </div>
                  );
                })
              )}
            </div>

            <p className="vs-ocr__disclaimer">
              Confidence reflects measured OCR recognition certainty. Missing or low-confidence fields require human verification and do not confirm document authenticity.
            </p>
          </section>
        </div>
      )}

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/preview')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Preview</span>
        </Button>
        <Button
          variant="primary"
          size="lg"
          onClick={() => navigate('/screening/validation')}
          disabled={loading}
        >
          <span>Continue to Validation</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>
    </DashboardLayout>
  );
}
