import { useNavigate } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, ArrowRight, UserCheck } from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import Button from '../../common/components/Button/Button';
import './FaceVerification.css';

export default function FaceVerification() {
  const navigate = useNavigate();

  return (
    <DashboardLayout
      title="Face"
      accentTitle="Verification"
      subtitle="Biometric portrait comparison and anti-spoofing liveness checks."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Face Verification' },
      ]}
      bannerIcon={UserCheck}
    >
      <ScreeningStepper currentStep={6} />

      <section className="vs-card vs-card--glow-purple" style={{ padding: '28px' }}>
        <div className="vs-status-banner is-warn">
          <AlertTriangle size={20} aria-hidden="true" />
          <div>
            <strong>Face Verification Not Yet Implemented</strong>
            <p>
              Biometric face embedding comparison and anti-spoofing liveness verification are scheduled for Phase 4. No simulated similarity percentages are displayed.
            </p>
          </div>
        </div>
      </section>

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/tampering')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Tampering Detection</span>
        </Button>
        <Button variant="primary" size="lg" onClick={() => navigate('/screening/risk-assessment')}>
          <span>Continue to Risk Assessment</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>
    </DashboardLayout>
  );
}
