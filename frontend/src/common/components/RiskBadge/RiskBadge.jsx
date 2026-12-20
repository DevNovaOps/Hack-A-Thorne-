import { AlertTriangle, CheckCircle2, Flag, MinusCircle } from 'lucide-react';
import './RiskBadge.css';

export default function RiskBadge({ level = 'Low', label }) {
  const normalized = String(level).toLowerCase();
  let variant = 'neutral';
  let Icon = MinusCircle;

  if (
    ['low', 'cleared', 'passed', 'completed', 'approve', 'approved', 'matched', 'authentic', 'valid', 'no_anomaly_detected'].includes(
      normalized
    )
  ) {
    variant = 'success';
    Icon = CheckCircle2;
  } else if (
    ['medium', 'moderate', 'warning', 'flagged', 'review', 'needs review', 'needs_review', 'pending', 'escalated', 'not calculated', 'insufficient'].includes(normalized)
  ) {
    variant = 'warning';
    Icon = AlertTriangle;
  } else if (
    ['high', 'critical', 'high risk', 'reject', 'rejected', 'failed', 'mismatch', 'potential_anomaly', 'analysis_failed'].includes(
      normalized
    )
  ) {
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
