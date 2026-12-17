import { useState } from 'react';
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
  Save,
  ScanText,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import PassportGraphic from '../../common/components/PassportGraphic/PassportGraphic';
import Button from '../../common/components/Button/Button';
import { useScreening } from '../../hooks/useScreening';
import { downloadJson, triggerPrintPdf } from '../../common/scripts/common';
import { computeAverageConfidence } from './OCRResults.js';
import './OCRResults.css';

export default function OCRResults() {
  const navigate = useNavigate();
  const { workflowData, uploadedFile, updateOcrField, addToast } = useScreening();
  const [editing, setEditing] = useState(false);
  const [rawExpanded, setRawExpanded] = useState(true);
  const [zoom, setZoom] = useState(100);

  const avgConfidence = computeAverageConfidence(workflowData.ocrFields);

  const handleToggleEdit = () => {
    if (editing) {
      addToast({
        type: 'success',
        title: 'OCR Fields Saved',
        message: 'Updated fields synced across validation and report modules.',
      });
    }
    setEditing((p) => !p);
  };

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
          <Button
            variant="secondary"
            size="sm"
            onClick={() => downloadJson(workflowData.ocrFields, `${workflowData.caseId}-ocr.json`)}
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
      <ScreeningStepper currentStep={3} showSubTabs />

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
              <span>Extracted raw text &amp; MRZ</span>
              {rawExpanded ? <ChevronUp size={16} /> : <ChevronDown size={16} />}
            </button>
            {rawExpanded && (
              <pre className="vs-ocr__raw-pre">
                {workflowData.rawOcrLines.join('\n')}
              </pre>
            )}
          </div>
        </section>

        {/* Right Extracted Information Table */}
        <section className="vs-card vs-card--glow-purple vs-ocr__info-card">
          <div className="vs-ocr__status-banner">
            <div className="vs-ocr__status-left">
              <CheckCircle2 size={20} className="ok" aria-hidden="true" />
              <div>
                <strong>OCR Extraction Completed</strong>
                <span>
                  {workflowData.ocrFields.length} fields extracted • Average confidence: {avgConfidence}%
                </span>
              </div>
            </div>
            <span className="vs-ocr__demo-tag">
              {avgConfidence >= 95 ? 'High Confidence' : 'Simulated OCR'}
            </span>
          </div>

          <div className="vs-card-head">
            <div className="vs-card-head__title">
              <Layers size={18} aria-hidden="true" />
              <h2>Extracted information</h2>
            </div>

            <Button
              variant={editing ? 'primary' : 'secondary'}
              size="sm"
              onClick={handleToggleEdit}
            >
              {editing ? <Save size={14} aria-hidden="true" /> : <Edit3 size={14} aria-hidden="true" />}
              <span>{editing ? 'Save edits' : 'Edit fields'}</span>
            </Button>
          </div>

          <div className="vs-ocr__fields-table">
            <div className="vs-ocr__fields-head">
              <span>Field</span>
              <span>Extracted Value</span>
              <span>Confidence</span>
            </div>

            {workflowData.ocrFields.map((field) => {
              const conf = field.confidence;
              const isWarn = typeof conf === 'number' && conf < 85;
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
                      <span>{field.value}</span>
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
                      <span className="muted">—</span>
                    )}
                  </div>
                </div>
              );
            })}
          </div>

          <p className="vs-ocr__disclaimer">
            Confidence reflects optical character certainty (demo simulation), not final document authenticity.
          </p>
        </section>
      </div>

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/preview')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Preview</span>
        </Button>
        <Button variant="primary" size="lg" onClick={() => navigate('/screening/validation')}>
          <span>Continue to Validation</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>
    </DashboardLayout>
  );
}
