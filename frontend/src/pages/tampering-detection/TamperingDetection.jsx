import { useNavigate } from 'react-router-dom';
import { AlertTriangle, ArrowLeft, ArrowRight, Layers } from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import PassportGraphic from '../../common/components/PassportGraphic/PassportGraphic';
import Button from '../../common/components/Button/Button';
import { useScreening } from '../../hooks/useScreening';
import './TamperingDetection.css';

export default function TamperingDetection() {
  const navigate = useNavigate();
  const { workflowData, uploadedFile } = useScreening();

  return (
    <DashboardLayout
      title="Tampering"
      accentTitle="Detection"
      subtitle="Forensic photo replacement, text alteration, stamp forgery, and metadata analysis."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Tampering Detection' },
      ]}
      bannerIcon={Layers}
    >
      <ScreeningStepper currentStep={5} />

      <div className="vs-tamper__grid">
        <section className="vs-card vs-card--glow-blue vs-tamper__compare-card">
          <div className="vs-card-head">
            <div className="vs-card-head__title">
              <Layers size={18} aria-hidden="true" />
              <h2>Uploaded document</h2>
            </div>
          </div>
          <PassportGraphic subject={workflowData} uploadedFile={uploadedFile} compact />
        </section>

        <section className="vs-card vs-card--glow-purple vs-tamper__findings-card">
          <div className="vs-status-banner is-warn">
            <AlertTriangle size={20} aria-hidden="true" />
            <div>
              <strong>Tampering Detection Not Yet Implemented</strong>
              <p>
                Error Level Analysis (ELA), pixel-level splicing detection, and forensic metadata tampering checks are scheduled for Phase 4. No fabricated tampering scores are displayed.
              </p>
            </div>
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
    </DashboardLayout>
  );
}
