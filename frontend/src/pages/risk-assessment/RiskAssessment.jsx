import { useNavigate } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, ArrowRight } from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import Button from '../../common/components/Button/Button';
import './RiskAssessment.css';

export default function RiskAssessment() {
  const navigate = useNavigate();

  return (
    <DashboardLayout
      title="Risk"
      accentTitle="Assessment"
      subtitle="Combined multi-module AI risk scoring and officer recommendations."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Risk Assessment' },
      ]}
      bannerIcon={AlertTriangle}
    >
      <ScreeningStepper currentStep={7} />

      <section className="vs-card vs-card--glow-blue" style={{ padding: '28px' }}>
        <div className="vs-status-banner is-warn">
          <AlertTriangle size={20} aria-hidden="true" />
          <div>
            <strong>AI Risk Assessment Not Yet Implemented</strong>
            <p>
              Composite multi-module risk scoring (`risk_score`) remains uncomputed (`null`) until tampering detection and biometric verification modules are added in Phase 4+.
            </p>
          </div>
        </div>
      </section>

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/face-verification')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Face Verification</span>
        </Button>
        <Button variant="primary" size="lg" onClick={() => navigate('/screening/report')}>
          <span>Continue to Screening Report</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>
    </DashboardLayout>
  );
}
