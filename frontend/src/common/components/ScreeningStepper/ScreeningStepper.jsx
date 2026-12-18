import { Link } from 'react-router-dom';
import { Check } from 'lucide-react';
import './ScreeningStepper.css';

const STEPS = [
  { num: 1, label: 'Upload', path: '/screening/new' },
  { num: 2, label: 'Preview', path: '/screening/preview' },
  { num: 3, label: 'OCR Results', path: '/screening/ocr' },
  { num: 4, label: 'Validation', path: '/screening/validation' },
  { num: 5, label: 'Tampering', path: '/screening/tampering' },
  { num: 6, label: 'Face Match', path: '/screening/face-verification' },
  { num: 7, label: 'Risk Score', path: '/screening/risk-assessment' },
  { num: 8, label: 'Report', path: '/screening/report' },
];

export default function ScreeningStepper({ currentStep = 1 }) {
  return (
    <div className="vs-stepper-wrap">
      <ol className="vs-stepper" aria-label="Screening progress">
        {STEPS.map((step, index) => {
          const isCompleted = step.num < currentStep;
          const isActive = step.num === currentStep;
          return (
            <li key={step.num} className="vs-stepper__item">
              <Link
                to={step.path}
                className={`vs-stepper__pill ${isCompleted ? 'is-completed' : ''} ${isActive ? 'is-active' : ''}`}
                aria-current={isActive ? 'step' : undefined}
              >
                <span className="vs-stepper__circle">
                  {isCompleted ? <Check size={13} aria-hidden="true" /> : step.num}
                </span>
                <span className="vs-stepper__label">
                  {step.num}. {step.label}
                </span>
              </Link>
              {index < STEPS.length - 1 && (
                <span
                  className={`vs-stepper__line ${isCompleted ? 'is-completed' : ''}`}
                  aria-hidden="true"
                />
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
