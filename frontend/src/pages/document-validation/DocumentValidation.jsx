import { useCallback, useEffect, useState } from 'react';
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
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import PassportGraphic from '../../common/components/PassportGraphic/PassportGraphic';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import LoadingAnimation from '../../common/components/LoadingAnimation/LoadingAnimation';
import { useScreening } from '../../hooks/useScreening';
import { downloadJson, triggerPrintPdf } from '../../common/scripts/common';
import './DocumentValidation.css';

export default function DocumentValidation() {
  const navigate = useNavigate();
  const { workflowData, uploadedFile, runValidationForDocument } = useScreening();

  const [expandedId, setExpandedId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [valError, setValError] = useState('');

  const documentId = uploadedFile?.documentId || workflowData.id;

  const executeValidation = useCallback(
    async ({ force = false } = {}) => {
      if (!documentId) return;
      try {
        setLoading(true);
        setValError('');
        await runValidationForDocument(documentId, { force });
      } catch (err) {
        setValError(err?.message || 'Document validation could not be completed.');
      } finally {
        setLoading(false);
      }
    },
    [documentId, runValidationForDocument]
  );

  useEffect(() => {
    if (documentId && workflowData.validationChecks.length === 0) {
      executeValidation({ force: false });
    }
  }, [documentId, workflowData.validationChecks.length, executeValidation]);

  const checks = workflowData.validationChecks || [];
  const passedCount = checks.filter((c) => c.rawStatus === 'PASS').length;
  const failedCount = checks.filter((c) => c.rawStatus === 'FAIL').length;
  const reviewCount = checks.filter(
    (c) => c.rawStatus === 'NEEDS_REVIEW' || c.rawStatus === 'WARNING'
  ).length;
  const naCount = checks.filter((c) => c.rawStatus === 'NOT_APPLICABLE').length;

  if (!documentId) {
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
      >
        <ScreeningStepper currentStep={4} />
        <section className="vs-card" style={{ padding: '28px', textAlign: 'center' }}>
          <h2>No Document Staged for Validation</h2>
          <p style={{ color: 'var(--secondary-text)', margin: '10px 0 20px' }}>
            Upload a document and run OCR extraction before validating rules.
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
            onClick={() => executeValidation({ force: true })}
            disabled={loading}
          >
            <RefreshCw size={14} aria-hidden="true" />
            <span>{loading ? 'Validating...' : 'Re-run Validation'}</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => downloadJson(checks, `${workflowData.caseId || 'document'}-validation.json`)}
            disabled={checks.length === 0}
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
      <ScreeningStepper currentStep={4} />

      {loading ? (
        <section className="vs-card" style={{ padding: '40px', display: 'grid', placeItems: 'center' }}>
          <LoadingAnimation label="Evaluating document validation rules & MRZ consistency..." />
        </section>
      ) : valError ? (
        <section className="vs-card" style={{ padding: '28px' }}>
          <div className="vs-auth-alert is-error" role="alert" style={{ marginBottom: '16px' }}>
            {valError}
          </div>
          <Button variant="primary" onClick={() => executeValidation({ force: true })}>
            <RefreshCw size={15} aria-hidden="true" />
            <span>Retry Validation</span>
          </Button>
        </section>
      ) : (
        <>
          {/* Top 3 Summary Cards */}
          <div className="vs-val__summary-strip">
            <div className="vs-card vs-card--glow-green vs-val__stat-pill">
              <CheckCircle2 size={22} className="ok" aria-hidden="true" />
              <div>
                <strong>Passed &nbsp;{passedCount}</strong>
                <span>Verified structural &amp; format rules</span>
              </div>
            </div>
            <div className="vs-card vs-card--glow-amber vs-val__stat-pill">
              <AlertTriangle size={22} className="warn" aria-hidden="true" />
              <div>
                <strong>Failed / Review &nbsp;{failedCount + reviewCount}</strong>
                <span>
                  {failedCount > 0
                    ? `${failedCount} inconsistency(ies), ${reviewCount} review`
                    : reviewCount > 0
                      ? `${reviewCount} check(s) require manual review`
                      : 'No inconsistencies detected'}
                </span>
              </div>
            </div>
            <div className="vs-card vs-val__stat-pill">
              <MinusCircle size={22} className="muted" aria-hidden="true" />
              <div>
                <strong>Not applicable &nbsp;{naCount}</strong>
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
                {checks.length === 0 ? (
                  <p style={{ color: 'var(--secondary-text)', padding: '16px' }}>
                    No validation findings available yet.
                  </p>
                ) : (
                  checks.map((check) => {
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
                          <RiskBadge level={check.status} label={check.rawStatus} />
                        </button>

                        {isOpen && (
                          <div className="vs-val__detail">
                            <span>
                              Rule <code>{check.id}</code> (Severity: <strong>{check.severity}</strong>):{' '}
                              {check.finding}
                            </span>
                          </div>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </section>

            {/* Right Preview + Review Action */}
            <aside className="vs-card vs-card--glow-blue vs-val__side-card">
              <PassportGraphic subject={workflowData} uploadedFile={uploadedFile} compact />

              {failedCount > 0 || reviewCount > 0 ? (
                <div className="vs-val__alert is-warn">
                  <AlertTriangle size={18} aria-hidden="true" />
                  <div>
                    <strong>Manual review recommended</strong>
                    <p>
                      Validation inconsistencies indicate fields needing human confirmation and do not confirm fraud on their own.
                    </p>
                  </div>
                </div>
              ) : (
                <div className="vs-val__alert is-ok">
                  <CheckCircle2 size={18} aria-hidden="true" />
                  <div>
                    <strong>Structural Validation Passed</strong>
                    <p>All applicable format, date, and consistency checks passed.</p>
                  </div>
                </div>
              )}

              <Button variant="secondary" onClick={() => navigate('/screening/ocr')}>
                <Edit3 size={15} aria-hidden="true" />
                <span>Review OCR fields</span>
              </Button>
            </aside>
          </div>
        </>
      )}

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
