import { AlertTriangle, CheckCircle2, Flag, MinusCircle } from 'lucide-react';
import './RiskBadge.css';

export default function RiskBadge({ level = 'Low', label }) {
  const normalized = String(level).toLowerCase();
  let variant = 'neutral';
  let Icon = MinusCircle;

  if (['low', 'cleared', 'passed', 'approve', 'approved', 'matched', 'authentic', 'valid'].includes(normalized)) {
    variant = 'success';
    Icon = CheckCircle2;
  } else if (['medium', 'flagged', 'review', 'needs review', 'pending'].includes(normalized)) {
    variant = 'warning';
    Icon = AlertTriangle;
  } else if (['high', 'high risk', 'reject', 'rejected', 'failed', 'mismatch'].includes(normalized)) {
    variant = 'danger';
    Icon = Flag;
  }

  return (
    <span className={`vs-badge vs-badge--${variant}`}>
      <Icon size={13} aria-hidden="true" />
      <span>{label || level}</span>
    </span>
  );
}
