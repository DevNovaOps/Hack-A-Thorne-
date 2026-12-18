import { useNavigate } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, ClipboardCheck, FileText } from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import { useScreening } from '../../hooks/useScreening';
import { downloadJson, triggerPrintPdf } from '../../common/scripts/common';
import './ScreeningReport.css';

export default function ScreeningReport() {
  const navigate = useNavigate();
  const { workflowData } = useScreening();

  const ocrCount = workflowData.ocrFields.filter((f) => f.value).length;
  const valPassed = workflowData.validationChecks.filter((c) => c.rawStatus === 'PASS').length;
  const valTotal = workflowData.validationChecks.length;

  return (
    <DashboardLayout
      title="Screening"
      accentTitle="Report"
      subtitle="Summary of implemented Phase 3 OCR & Validation results and pending Phase 4+ modules."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Report' },
      ]}
      bannerIcon={ClipboardCheck}
      headerActions={
        <>
          <Button
            variant="secondary"
            size="sm"
            onClick={() =>
              downloadJson(
                {
                  caseId: workflowData.caseId,
                  ocrFields: workflowData.ocrFields,
                  validationChecks: workflowData.validationChecks,
                },
                `${workflowData.caseId || 'screening'}-report.json`
              )
            }
          >
            <span>Export JSON</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={triggerPrintPdf}>
            <FileText size={14} aria-hidden="true" />
            <span>Print PDF</span>
          </Button>
        </>
      }
    >
      <ScreeningStepper currentStep={8} />

      <section className="vs-card vs-card--glow-blue" style={{ padding: '24px', marginBottom: '20px' }}>
        <div className="vs-status-banner is-warn" style={{ marginBottom: '18px' }}>
          <AlertTriangle size={20} aria-hidden="true" />
          <div>
            <strong>Automated Final Decision Pending Phase 4+ Modules</strong>
            <p>
              Steps 1–4 (Upload, Preview, OCR Extraction, Document Validation) reflect real MySQL &amp; OCR data. Steps 5–7 (Tampering, Face Match, AI Risk Score) are not yet implemented.
            </p>
          </div>
        </div>

        <div className="vs-table-wrap">
          <table className="vs-table">
            <thead>
              <tr>
                <th>Module</th>
                <th>Measured Output</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td><strong>OCR Extraction</strong></td>
                <td>{ocrCount} of {workflowData.ocrFields.length} fields detected</td>
                <td><RiskBadge level={ocrCount > 0 ? 'Passed' : 'Pending'} /></td>
              </tr>
              <tr>
                <td><strong>Document Validation</strong></td>
                <td>{valPassed} of {valTotal} rules passed</td>
                <td><RiskBadge level={valTotal > 0 ? 'Passed' : 'Pending'} /></td>
              </tr>
              <tr>
                <td><strong>Tampering Detection</strong></td>
                <td>Not implemented yet (Phase 4+)</td>
                <td><RiskBadge level="Pending" label="Not Implemented" /></td>
              </tr>
              <tr>
                <td><strong>Face Verification</strong></td>
                <td>Not implemented yet (Phase 4+)</td>
                <td><RiskBadge level="Pending" label="Not Implemented" /></td>
              </tr>
              <tr>
                <td><strong>AI Risk Assessment</strong></td>
                <td>Not implemented yet (Phase 4+)</td>
                <td><RiskBadge level="Pending" label="Not Implemented" /></td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/risk-assessment')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Risk Assessment</span>
        </Button>
        <Button variant="primary" onClick={() => navigate('/history')}>
          <span>View Screening History</span>
        </Button>
      </div>
    </DashboardLayout>
  );
}
