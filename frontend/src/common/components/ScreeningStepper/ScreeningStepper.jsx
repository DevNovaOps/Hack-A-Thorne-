import { Link, useLocation } from 'react-router-dom';
import {
  AlertTriangle,
  Check,
  Layers,
  ScanText,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';
import { SCREENING_SUB_TABS } from '../../scripts/navigation';
import './ScreeningStepper.css';

const SUB_ICONS = {
  ScanText,
  ShieldCheck,
  Layers,
  UserCheck,
  AlertTriangle,
};

const STEPS = [
  { num: 1, label: 'Upload', path: '/screening/new' },
  { num: 2, label: 'Preview', path: '/screening/preview' },
  { num: 3, label: 'Analysis', path: '/screening/ocr' },
  { num: 4, label: 'Officer review', path: '/screening/report' },
];

export default function ScreeningStepper({ currentStep = 1, showSubTabs = false }) {
  const { pathname } = useLocation();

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
              >
                <span className="vs-stepper__circle">
                  {isCompleted ? <Check size={14} aria-hidden="true" /> : step.num}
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

      {showSubTabs && (
        <nav className="vs-subtabs" aria-label="Analysis modules">
          {SCREENING_SUB_TABS.map((tab) => {
            const Icon = SUB_ICONS[tab.icon] || ScanText;
            const active = pathname === tab.path;
            return (
              <Link
                key={tab.id}
                to={tab.path}
                className={`vs-subtabs__link ${active ? 'is-active' : ''}`}
                aria-current={active ? 'page' : undefined}
              >
                <Icon size={15} aria-hidden="true" />
                <span>{tab.label}</span>
              </Link>
            );
          })}
        </nav>
      )}
    </div>
  );
}
