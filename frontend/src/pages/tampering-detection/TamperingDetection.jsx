import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  FileText,
  Layers,
  ShieldCheck,
  ZoomIn,
  ZoomOut,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import PassportGraphic from '../../common/components/PassportGraphic/PassportGraphic';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import { useScreening } from '../../hooks/useScreening';
import { triggerPrintPdf } from '../../common/scripts/common';
import { TAMPERING_FORENSIC_DETAILS } from './TamperingDetection.js';
import './TamperingDetection.css';

export default function TamperingDetection() {
  const navigate = useNavigate();
  const { workflowData, uploadedFile } = useScreening();
  const [zoom, setZoom] = useState(100);
  const [showHighlights, setShowHighlights] = useState(true);
  const [showHeatmap, setShowHeatmap] = useState(true);
  const [evidenceItem, setEvidenceItem] = useState(null);

  const hasFlags = workflowData.tamperingModules.some((m) => m.result === 'Review');

  return (
    <DashboardLayout
      title="Tampering"
      accentTitle="Detection"
      subtitle="Inspect potential photo replacement, text alteration, stamp forgery, and metadata anomalies."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Tampering Detection' },
      ]}
      bannerIcon={Layers}
      headerActions={
        <Button variant="secondary" size="sm" onClick={triggerPrintPdf}>
          <FileText size={14} aria-hidden="true" />
          <span>Export Report</span>
        </Button>
      }
    >
      <ScreeningStepper currentStep={3} showSubTabs />

      <div className="vs-tamper__grid">
        {/* Left Side-by-Side Comparison + Heatmap */}
        <section className="vs-card vs-card--glow-blue vs-tamper__compare-card">
          <div className="vs-card-head">
            <div className="vs-card-head__title">
              <Layers size={18} aria-hidden="true" />
              <h2>Document comparison</h2>
            </div>

            <div className="vs-tamper__controls">
              <button type="button" onClick={() => setZoom((z) => Math.max(80, z - 10))} aria-label="Zoom out">
                <ZoomOut size={14} />
              </button>
              <span>{zoom}%</span>
              <button type="button" onClick={() => setZoom((z) => Math.min(125, z + 10))} aria-label="Zoom in">
                <ZoomIn size={14} />
              </button>
            </div>
          </div>

          <div className="vs-tamper__dual">
            <div className="vs-tamper__pane">
              <span className="vs-tamper__pane-tag">Original upload</span>
              <PassportGraphic subject={workflowData} uploadedFile={uploadedFile} zoom={zoom} compact />
            </div>

            <div className="vs-tamper__pane">
              <span className="vs-tamper__pane-tag">Analyzed image {showHeatmap ? '(ELA Heatmap)' : ''}</span>
              <div className="vs-tamper__heat-row">
                <PassportGraphic
                  subject={workflowData}
                  uploadedFile={uploadedFile}
                  zoom={zoom}
                  showTamperHighlights={showHighlights && hasFlags}
                  showHeatmap={showHeatmap}
                  compact
                />
                {showHeatmap && (
                  <div className="vs-tamper__spectrum" aria-label="Tampering intensity scale">
                    <span>High</span>
                    <i className="bar" />
                    <span>Med</span>
                    <span className="low">Low</span>
                  </div>
                )}
              </div>
            </div>
          </div>

          <div className="vs-tamper__toggles">
            <label className="vs-toggle-check">
              <input
                type="checkbox"
                checked={showHighlights}
                onChange={(e) => setShowHighlights(e.target.checked)}
              />
              <span>Show flagged regions</span>
            </label>

            <label className="vs-toggle-check">
              <input
                type="checkbox"
                checked={showHeatmap}
                onChange={(e) => setShowHeatmap(e.target.checked)}
              />
              <span>ELA tampering heatmap overlay</span>
            </label>
          </div>

          {hasFlags ? (
            <div className="vs-status-banner is-warn">
              <AlertTriangle size={18} aria-hidden="true" />
              <div>
                <strong>Potential alteration detected • Officer review required</strong>
                <p>A flagged region is a forensic signal for manual inspection, not an automated decision.</p>
              </div>
            </div>
          ) : (
            <div className="vs-status-banner is-ok">
              <CheckCircle2 size={18} aria-hidden="true" />
              <div>
                <strong>No Tampering Detected • Authentic Document Structure</strong>
                <p>All 4 forensic modules report consistent compression and typography across the document.</p>
              </div>
            </div>
          )}
        </section>

        {/* Right Analysis Findings */}
        <section className="vs-card vs-card--glow-purple vs-tamper__findings-card">
          <div className="vs-card-head">
            <div className="vs-card-head__title">
              <ShieldCheck size={18} aria-hidden="true" />
              <h2>Analysis findings</h2>
            </div>
            <RiskBadge level={hasFlags ? 'Review' : 'Authentic'} />
          </div>

          <div className="vs-tamper__list">
            {workflowData.tamperingModules.map((mod) => {
              const isWarn = mod.result === 'Review';
              return (
                <div key={mod.id} className="vs-tamper__mod-card">
                  <div className="vs-tamper__mod-top">
                    <strong>{mod.label}</strong>
                    <RiskBadge level={mod.result} />
                  </div>
                  <p>{mod.detail}</p>
                  <div className="vs-tamper__mod-foot">
                    <div className="vs-tamper__conf-bar">
                      <div
                        className={isWarn ? 'warn' : 'ok'}
                        style={{ width: `${mod.confidence || 0}%` }}
                      />
                    </div>
                    <span className="vs-tamper__conf-val">
                      {typeof mod.confidence === 'number' ? `${mod.confidence}%` : '—'}
                    </span>
                    <button
                      type="button"
                      className="vs-tamper__ev-btn"
                      onClick={() => setEvidenceItem(mod)}
                    >
                      <Eye size={13} aria-hidden="true" />
                      <span>View evidence</span>
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      </div>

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

      <Modal
        isOpen={Boolean(evidenceItem)}
        onClose={() => setEvidenceItem(null)}
        title={evidenceItem ? `${evidenceItem.label} — Forensic Evidence` : ''}
        subtitle="Simulated Error Level Analysis & Metadata Evidence Breakdown"
        maxWidth="540px"
      >
        {evidenceItem && (
          <div className="vs-tamper-modal">
            <div className="vs-tamper-modal__row">
              <span>Status:</span>
              <RiskBadge level={evidenceItem.result} />
            </div>
            <p className="vs-tamper-modal__desc">
              <strong>Methodology:</strong> {TAMPERING_FORENSIC_DETAILS[evidenceItem.id]}
            </p>
            <p className="vs-tamper-modal__desc">
              <strong>Observed Finding:</strong> {evidenceItem.detail}
            </p>
            <div className="vs-tamper-modal__note">
              Simulated demo forensic indicator for officer verification.
            </div>
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
}
