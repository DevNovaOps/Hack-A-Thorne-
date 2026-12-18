import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  CheckCircle2,
  ClipboardCheck,
  Download,
  Eye,
  FileText,
  Layers,
  ShieldCheck,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import PassportGraphic from '../../common/components/PassportGraphic/PassportGraphic';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import { useAuth } from '../../hooks/useAuth';
import { useScreening } from '../../hooks/useScreening';
import { downloadJson, triggerPrintPdf } from '../../common/scripts/common';
import { submitOfficerDecision } from '../../services/screeningService';
import { OFFICER_DECISION_OPTIONS } from './ScreeningReport.js';
import './ScreeningReport.css';

export default function ScreeningReport() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const {
    workflowData,
    uploadedFile,
    officerDecision,
    saveDecisionDraft,
    recordOfficerDecision,
    addToast,
  } = useScreening();

  const [trackedCaseId, setTrackedCaseId] = useState(workflowData.caseId);
  const [decision, setDecision] = useState(officerDecision.decision);
  const [notes, setNotes] = useState(officerDecision.notes);
  const [evidenceReviewed, setEvidenceReviewed] = useState(true);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [evidenceModalOpen, setEvidenceModalOpen] = useState(false);

  if (workflowData.caseId !== trackedCaseId) {
    setTrackedCaseId(workflowData.caseId);
    setDecision(officerDecision.decision);
    setNotes(officerDecision.notes);
  }

  const activeOfficerName = officerDecision.decidedBy || user?.name || 'Officer Tan';

  const getField = (key) =>
    workflowData.ocrFields.find((f) => f.key === key)?.value || '—';

  const moduleRows = [
    {
      module: 'OCR Extraction',
      finding: `${workflowData.ocrFields.length} identity fields extracted`,
      status: workflowData.ocrFields.some((f) => f.reviewRequired) ? 'Review' : 'Passed',
    },
    {
      module: 'Document Validation',
      finding: `${workflowData.validationChecks.filter((c) => c.status === 'Passed').length} checks passed`,
      status: workflowData.validationChecks.some((c) => c.status === 'Review') ? 'Review' : 'Passed',
    },
    {
      module: 'Tampering Detection',
      finding: workflowData.tamperingModules.some((m) => m.result === 'Review')
        ? 'Flagged regions require review'
        : 'No manipulation detected',
      status: workflowData.tamperingModules.some((m) => m.result === 'Review') ? 'Review' : 'Passed',
    },
    {
      module: 'Face Verification',
      finding: `${workflowData.faceVerification.similarity}% similarity`,
      status: workflowData.faceVerification.verdict,
    },
    {
      module: 'Risk Assessment',
      finding: `${workflowData.riskAssessment.overallScore}/100 overall risk`,
      status: workflowData.riskAssessment.level,
    },
  ];

  const handleSaveDraft = () => {
    saveDecisionDraft({ decision, notes });
    addToast({
      type: 'info',
      title: 'Draft Saved',
      message: `Draft officer notes preserved for ${workflowData.caseId}.`,
    });
  };

  const handleConfirmDecision = async () => {
    try {
      setSubmitting(true);
      await submitOfficerDecision(workflowData.caseId, { decision, notes });
      recordOfficerDecision({ decision, notes });
      setConfirmOpen(false);
      addToast({
        type: 'success',
        title: 'Officer Decision Recorded',
        message: `${workflowData.caseId} marked as "${decision}".`,
      });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Submission Error',
        message: err.message || 'Unable to record officer decision.',
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDownloadJson = () => {
    const exportPayload = {
      caseId: workflowData.caseId,
      generatedAt: new Date().toISOString(),
      simulatedDemoReport: !workflowData.isCustomUpload,
      subject: {
        fullName: getField('fullName'),
        documentType: uploadedFile?.category || workflowData.documentType,
        documentNumber: getField('documentNumber'),
        nationality: getField('nationality'),
        dateOfBirth: getField('dateOfBirth'),
        expiryDate: getField('expiryDate'),
      },
      riskScore: workflowData.riskAssessment.overallScore,
      riskLevel: workflowData.riskAssessment.level,
      officerDecision: {
        decision,
        notes,
        decidedBy: activeOfficerName,
        confirmed: officerDecision.confirmed,
      },
      moduleSummary: moduleRows,
    };
    downloadJson(exportPayload, `${workflowData.caseId}-report.json`);
  };

  return (
    <DashboardLayout
      title="Screening"
      accentTitle="Report"
      subtitle="Review complete screening findings, download PDF/JSON records, and submit your officer decision."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Report' },
      ]}
      bannerIcon={ClipboardCheck}
      headerActions={
        <>
          <Button variant="secondary" size="sm" onClick={() => setEvidenceModalOpen(true)}>
            <Eye size={14} aria-hidden="true" />
            <span>View Evidence</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={handleDownloadJson}
          >
            <Download size={14} aria-hidden="true" />
            <span>Download JSON</span>
          </Button>
          <Button variant="primary" size="sm" onClick={triggerPrintPdf}>
            <FileText size={14} aria-hidden="true" />
            <span>Download PDF</span>
          </Button>
        </>
      }
    >
      <ScreeningStepper currentStep={4} />

      <div className="vs-report__grid">
        {/* Left Screening Summary & Detailed Results */}
        <section className="vs-card vs-card--glow-blue vs-report__summary-card">
          <div className="vs-report__meta-bar">
            <div className="vs-card-head__title">
              <Layers size={18} aria-hidden="true" />
              <h2>Screening summary</h2>
            </div>
            <div className="vs-report__case-tags">
              <span>Case ID: <strong>{workflowData.caseId}</strong></span>
              <RiskBadge
                level={officerDecision.confirmed ? decision : 'Pending'}
                label={officerDecision.confirmed ? `Decision: ${decision}` : 'Pending officer review'}
              />
            </div>
          </div>

          {/* Subject & Overall Risk Row */}
          <div className="vs-report__hero-row">
            <div className="vs-report__subject">
              <img
                src={workflowData.portraitUrl}
                alt={getField('fullName')}
                className="vs-report__avatar"
              />
              <dl className="vs-report__subject-dl">
                <div><dt>Full Name</dt><dd>{getField('fullName')}</dd></div>
                <div><dt>Document Type</dt><dd>{uploadedFile?.category || workflowData.documentType}</dd></div>
                <div><dt>Document No.</dt><dd>{getField('documentNumber')}</dd></div>
                <div><dt>Nationality</dt><dd>{getField('nationality')}</dd></div>
                <div><dt>Date of Birth</dt><dd>{getField('dateOfBirth')}</dd></div>
                <div><dt>Expiry Date</dt><dd>{getField('expiryDate')}</dd></div>
              </dl>
            </div>

            <div className={`vs-report__score-box is-${workflowData.riskAssessment.level.toLowerCase()}`}>
              <span>Overall Risk Score</span>
              <strong>
                {workflowData.riskAssessment.overallScore}
                <small>/100</small>
              </strong>
              <RiskBadge level={workflowData.riskAssessment.level} label={`${workflowData.riskAssessment.level} • Demo`} />
            </div>
          </div>

          {/* Module Breakdown Table */}
          <div className="vs-report__modules">
            <h3>Detailed module results</h3>
            <div className="vs-table-wrap">
              <table className="vs-table">
                <thead>
                  <tr>
                    <th>Module</th>
                    <th>Finding</th>
                    <th>Status</th>
                    <th>Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {moduleRows.map((row) => (
                    <tr key={row.module}>
                      <td><strong>{row.module}</strong></td>
                      <td>{row.finding}</td>
                      <td><RiskBadge level={row.status} /></td>
                      <td>
                        <button
                          type="button"
                          className="vs-report__ev-link"
                          onClick={() => setEvidenceModalOpen(true)}
                        >
                          <Eye size={13} /> View
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </section>

        {/* Right Officer Review Panel */}
        <aside className="vs-card vs-card--glow-purple vs-report__decision-card no-print">
          <div className="vs-card-head">
            <div className="vs-card-head__title">
              <ShieldCheck size={18} aria-hidden="true" />
              <h2>Officer decision</h2>
            </div>
            <RiskBadge level={officerDecision.confirmed ? decision : 'Pending'} />
          </div>

          <fieldset className="vs-decision-radios">
            <legend className="vs-field__label">Review outcome *</legend>
            {OFFICER_DECISION_OPTIONS.map((opt) => (
              <label
                key={opt.value}
                className={`vs-decision-option vs-decision-option--${opt.tone} ${
                  decision === opt.value ? 'is-selected' : ''
                }`}
              >
                <input
                  type="radio"
                  name="officerDecision"
                  value={opt.value}
                  checked={decision === opt.value}
                  onChange={() => setDecision(opt.value)}
                />
                <span>{opt.label}</span>
              </label>
            ))}
          </fieldset>

          <label className="vs-field">
            <span className="vs-field__label">Officer notes ({notes.length} / 500)</span>
            <textarea
              rows={4}
              maxLength={500}
              className="vs-textarea"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Describe the evidence reviewed and your decision reasoning..."
            />
          </label>

          <label className="vs-toggle-check">
            <input
              type="checkbox"
              checked={evidenceReviewed}
              onChange={(e) => setEvidenceReviewed(e.target.checked)}
            />
            <span>I reviewed the flagged evidence and identity match.</span>
          </label>

          <div className="vs-report__decision-meta">
            <div>
              <span>Decision Date &amp; Time</span>
              <strong>{officerDecision.decidedAt}</strong>
            </div>
            <div>
              <span>Decided By</span>
              <strong>{activeOfficerName}</strong>
            </div>
          </div>

          <div className="vs-report__decision-actions">
            <Button variant="secondary" onClick={handleSaveDraft}>
              Save draft
            </Button>
            <Button
              variant="primary"
              disabled={!evidenceReviewed}
              onClick={() => setConfirmOpen(true)}
            >
              <CheckCircle2 size={16} aria-hidden="true" />
              <span>Submit officer review</span>
            </Button>
          </div>
        </aside>
      </div>

      <div className="vs-workflow-footer no-print">
        <Button variant="secondary" onClick={() => navigate('/screening/risk-assessment')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Risk Assessment</span>
        </Button>
        <Button variant="secondary" onClick={() => navigate(`/cases/${workflowData.caseId}`)}>
          <span>Open Case File ({workflowData.caseId})</span>
        </Button>
      </div>

      {/* Confirmation Modal */}
      <Modal
        isOpen={confirmOpen}
        onClose={() => setConfirmOpen(false)}
        title="Confirm Officer Decision"
        subtitle={`Finalize decision for case ${workflowData.caseId}`}
        maxWidth="480px"
      >
        <div className="vs-confirm-modal">
          <p>
            You are about to record <strong>{decision}</strong> for{' '}
            <strong>{getField('fullName')}</strong> ({getField('documentNumber')}).
          </p>
          <div className="vs-modal-actions">
            <Button variant="secondary" onClick={() => setConfirmOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleConfirmDecision} disabled={submitting}>
              {submitting ? 'Recording...' : 'Confirm & Record Decision'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* Evidence Gallery Modal */}
      <Modal
        isOpen={evidenceModalOpen}
        onClose={() => setEvidenceModalOpen(false)}
        title={`Evidence Inspection — ${workflowData.caseId}`}
        subtitle="Document scan, biometric portraits, and forensic checks"
        maxWidth="700px"
      >
        <div className="vs-evidence-modal">
          <PassportGraphic subject={workflowData} uploadedFile={uploadedFile} showOcrBoxes />
          <div className="vs-evidence-modal__summary">
            <div className="vs-evidence-modal__portraits">
              <div>
                <span>Document Portrait</span>
                <img src={workflowData.portraitUrl} alt="Document portrait" />
              </div>
              <div>
                <span>Presented Portrait</span>
                <img
                  src={workflowData.liveCaptureUrl || workflowData.portraitUrl}
                  alt="Presented portrait"
                />
              </div>
            </div>
            <div className="vs-evidence-modal__findings">
              {workflowData.tamperingModules.map((mod) => (
                <div key={mod.id} className="vs-evidence-modal__row">
                  <span>{mod.label}</span>
                  <RiskBadge level={mod.result} />
                </div>
              ))}
            </div>
          </div>
        </div>
      </Modal>
    </DashboardLayout>
  );
}
