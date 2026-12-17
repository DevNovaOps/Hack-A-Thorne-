import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { KeyRound } from 'lucide-react';
import AuthLayout from '../../common/layouts/AuthLayout';
import Input from '../../common/components/Input/Input';
import Button from '../../common/components/Button/Button';
import { getPasswordStrength } from '../../common/scripts/validation';
import { resetOfficerPassword } from '../../services/authService';
import { useScreening } from '../../hooks/useScreening';
import { PASSWORD_RULES_HINT } from './ResetPassword.js';
import './ResetPassword.css';

export default function ResetPassword() {
  const navigate = useNavigate();
  const { addToast } = useScreening();

  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');

  const strength = getPasswordStrength(password);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (password.length < 8) {
      setError('Password must be at least 8 characters long.');
      return;
    }
    if (password !== confirm) {
      setError('Passwords do not match.');
      return;
    }
    await resetOfficerPassword({ token: 'demo-reset', newPassword: password });
    addToast({
      type: 'success',
      title: 'Password Updated',
      message: 'You can now sign in with your new password.',
    });
    navigate('/login');
  };

  return (
    <AuthLayout
      heading="Reset Password"
      subheading="Set a strong new password for your VeriShield AI officer account"
    >
      <form onSubmit={handleSubmit} className="vs-auth-form" noValidate>
        {error && <div className="vs-auth-alert is-error" role="alert">{error}</div>}

        <Input
          label="New Password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Enter new password"
          required
        />

        {password && (
          <div className="vs-strength">
            <div className="vs-strength__bars">
              {[1, 2, 3, 4].map((step) => (
                <span
                  key={step}
                  style={{
                    background: step <= strength.level ? strength.color : 'var(--border-subtle)',
                  }}
                />
              ))}
            </div>
            <span style={{ color: strength.color }}>{strength.label}</span>
          </div>
        )}

        <Input
          label="Confirm Password"
          type="password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          placeholder="Confirm new password"
          required
        />

        <p className="vs-auth-footnote">{PASSWORD_RULES_HINT}</p>

        <Button type="submit" variant="primary" size="lg">
          <KeyRound size={16} aria-hidden="true" />
          <span>Reset Password</span>
        </Button>

        <Link to="/login" className="vs-auth-link vs-auth-back">
          Return to Sign In
        </Link>
      </form>
    </AuthLayout>
  );
}
