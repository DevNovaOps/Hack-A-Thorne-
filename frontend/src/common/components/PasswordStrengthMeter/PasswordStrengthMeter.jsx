import { Check, Circle } from 'lucide-react';
import { getPasswordStrength } from '../../scripts/validation';
import './PasswordStrengthMeter.css';

const RULE_ITEMS = [
  { key: 'minLength', label: '8+ characters' },
  { key: 'hasUpper', label: 'Uppercase (A-Z)' },
  { key: 'hasLower', label: 'Lowercase (a-z)' },
  { key: 'hasNumber', label: 'Number (0-9)' },
  { key: 'hasSpecial', label: 'Special (!@#$)' },
];

export default function PasswordStrengthMeter({ password }) {
  if (!password) return null;

  const strength = getPasswordStrength(password);

  return (
    <div className="vs-pw-meter" aria-live="polite">
      <div className="vs-pw-meter__head">
        <span>Password Hardness</span>
        <span className="vs-pw-meter__label" style={{ color: strength.color }}>
          {strength.label} ({strength.percent}%)
        </span>
      </div>

      <div
        className="vs-pw-meter__track"
        role="progressbar"
        aria-valuenow={strength.percent}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Password strength"
      >
        <div
          className="vs-pw-meter__fill"
          style={{
            width: `${strength.percent}%`,
            backgroundColor: strength.color,
          }}
        />
      </div>

      <ul className="vs-pw-meter__rules">
        {RULE_ITEMS.map((item) => {
          const met = Boolean(strength.checks[item.key]);
          return (
            <li key={item.key} className={met ? 'is-met' : ''}>
              {met ? <Check size={12} aria-hidden="true" /> : <Circle size={10} aria-hidden="true" />}
              <span>{item.label}</span>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
