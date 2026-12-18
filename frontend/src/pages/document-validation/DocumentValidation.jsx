import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Download,
  Edit3,
  FileCheck,
  MinusCircle,
  ShieldCheck,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import PassportGraphic from '../../common/components/PassportGraphic/PassportGraphic';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import { useScreening } from '../../hooks/useScreening';
import { downloadJson, triggerPrintPdf } from '../../common/scripts/common';
import { summarizeValidationChecks } from './DocumentValidation.js';
import './DocumentValidation.css';

export default function DocumentValidation() {
  const navigate = useNavigate();
  const { workflowData, uploadedFile } = useScreening();
  const [expandedId, setExpandedId] = useState('expiry');

  const summary = summarizeValidationChecks(workflowData.validationChecks);

  const faceNeedsReview =
    workflowData.faceVerification.verdict === 'Review' ||
    workflowData.faceVerification.verdict === 'Mismatch';
  const ocrNeedsReview = workflowData.ocrFields.some((f) => f.reviewRequired);
  const datesCheck = workflowData.validationChecks.find((c) => c.id === 'dates');
  const datesNeedReview = datesCheck && datesCheck.status !== 'Passed';

  const consistencyItems = [
    {
      label: 'Face Match',
      status: faceNeedsReview ? 'Review' : 'Passed',
      badgeLabel: faceNeedsReview ? 'Needs Review' : 'Consistent',
    },
    {
      label: 'Personal Details',
      status: ocrNeedsReview ? 'Review' : 'Passed',
      badgeLabel: ocrNeedsReview ? 'Verify OCR' : 'Consistent',
    },
    {
      label: 'Field Relationships',
      status: datesNeedReview ? 'Review' : 'Passed',
      badgeLabel: datesNeedReview ? 'Verify Dates' : 'Consistent',
    },
  ];

  return (
    <DashboardLayout
      title="Document"
      accentTitle="Validation"
      subtitle="Verify document format, expiry rules, MRZ structure, and data consistency."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Document Validation' },
      ]}
      bannerIcon={ShieldCheck}
      headerActions={
        <>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => downloadJson(workflowData.validationChecks, `${workflowData.caseId}-validation.json`)}
          >
            <Download size={14} aria-hidden="true" />
            <span>Export JSON</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={triggerPrintPdf}>
            <FileCheck size={14} aria-hidden="true" />
            <span>Download PDF</span>
          </Button>
        </>
      }
    >
      <ScreeningStepper currentStep={3} showSubTabs />

      {/* Top 3 Summary Cards */}
      <div className="vs-val__summary-strip">
        <div className="vs-card vs-card--glow-green vs-val__stat-pill">
          <CheckCircle2 size={22} className="ok" aria-hidden="true" />
          <div>
            <strong>Passed &nbsp;{summary.passed}</strong>
            <span>Format, fields, consistency, type</span>
          </div>
        </div>
        <div className="vs-card vs-card--glow-amber vs-val__stat-pill">
          <AlertTriangle size={22} className="warn" aria-hidden="true" />
          <div>
            <strong>Needs review &nbsp;{summary.review}</strong>
            <span>{summary.review > 0 ? 'Expiry or date confirmation needed' : 'Zero manual exceptions'}</span>
          </div>
        </div>
        <div className="vs-card vs-val__stat-pill">
          <MinusCircle size={22} className="muted" aria-hidden="true" />
          <div>
            <strong>Not applicable &nbsp;{summary.na}</strong>
            <span>Exempt category checks</span>
          </div>
        </div>
      </div>

      <div className="vs-val__grid">
        {/* Left Validation Checks Table */}
        <section className="vs-card vs-card--glow-purple vs-val__checks-card">
          <div className="vs-card-head__title">
            <ShieldCheck size={18} aria-hidden="true" />
            <h2>Validation checks</h2>
          </div>

          <div className="vs-val__table">
            {workflowData.validationChecks.map((check) => {
              const isOpen = expandedId === check.id;
              return (
                <div key={check.id} className="vs-val__item">
                  <button
                    type="button"
                    className="vs-val__row"
                    onClick={() => setExpandedId(isOpen ? null : check.id)}
                    aria-expanded={isOpen}
                  >
                    <span className="vs-val__check-name">
                      {isOpen ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                      <strong>{check.label}</strong>
                    </span>
                    <span className="vs-val__finding">{check.finding}</span>
                    <RiskBadge level={check.status} />
                  </button>

                  {isOpen && (
                    <div className="vs-val__detail">
                      <span>
                        Rule Engine Finding: <strong>{check.finding}</strong>
                        {typeof check.confidence === 'number' && ` (${check.confidence}% confidence)`}
                      </span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>

          {/* Consistency Checks Mini Row */}
          <div className="vs-val__consistency">
            <h3>Consistency checks</h3>
            <div className="vs-val__consistency-grid">
              {consistencyItems.map((item) => (
                <div key={item.label} className="vs-val__consistency-box">
                  <span>{item.label}</span>
                  <RiskBadge level={item.status} label={item.badgeLabel} />
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Right Preview + Review Action */}
        <aside className="vs-card vs-card--glow-blue vs-val__side-card">
          <PassportGraphic subject={workflowData} uploadedFile={uploadedFile} compact />

          {summary.review > 0 ? (
            <div className="vs-val__alert is-warn">
              <AlertTriangle size={18} aria-hidden="true" />
              <div>
                <strong>Review required</strong>
                <p>Flagged fields need confirmation against the original document before finalizing.</p>
              </div>
            </div>
          ) : (
            <div className="vs-val__alert is-ok">
              <CheckCircle2 size={18} aria-hidden="true" />
              <div>
                <strong>Validation Passed</strong>
                <p>All mandatory passport fields, MRZ checksums, and expiration rules passed.</p>
              </div>
            </div>
          )}

          <Button variant="secondary" onClick={() => navigate('/screening/ocr')}>
            <Edit3 size={15} aria-hidden="true" />
            <span>Review OCR fields</span>
          </Button>
        </aside>
      </div>

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/ocr')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to OCR Results</span>
        </Button>
        <Button variant="primary" size="lg" onClick={() => navigate('/screening/tampering')}>
          <span>Continue to Tampering Detection</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>
    </DashboardLayout>
  );
}
