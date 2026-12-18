import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { KeyRound } from 'lucide-react';
import AuthLayout from '../../common/layouts/AuthLayout';
import Input from '../../common/components/Input/Input';
import Button from '../../common/components/Button/Button';
import PasswordStrengthMeter from '../../common/components/PasswordStrengthMeter/PasswordStrengthMeter';
import { validateStrongPassword } from '../../common/scripts/validation';
import { resetOfficerPassword } from '../../services/authService';
import { useScreening } from '../../hooks/useScreening';
import { PASSWORD_RULES_HINT } from './ResetPassword.js';
import './ResetPassword.css';

export default function ResetPassword() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { addToast } = useScreening();

  const uid = searchParams.get('uid') || '';
  const token = searchParams.get('token') || '';

  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!uid || !token) {
      setError('Missing or invalid password reset link parameters. Please request a new reset link.');
      return;
    }
    const passwordError = validateStrongPassword(password);
    if (passwordError) {
      setError(passwordError);
      return;
    }
    if (password !== confirm) {
      setError('Passwords do not match.');
      return;
    }

    try {
      setSubmitting(true);
      await resetOfficerPassword({
        uid,
        token,
        newPassword: password,
        confirmPassword: confirm,
      });
      addToast({
        type: 'success',
        title: 'Password Updated',
        message: 'You can now sign in with your new password.',
      });
      navigate('/login');
    } catch (err) {
      setError(err.message || 'Password reset failed. Please request a new link.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      heading="Reset Password"
      subheading="Set a new password for your VeriShield AI officer account"
    >
      <form onSubmit={handleSubmit} className="vs-auth-form" noValidate>
        {error && <div className="vs-auth-alert is-error" role="alert">{error}</div>}

        <Input
          label="New Password"
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="Enter new password"
          autoComplete="new-password"
          required
        />

        <PasswordStrengthMeter password={password} />

        <Input
          label="Confirm Password"
          type="password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          placeholder="Confirm new password"
          autoComplete="new-password"
          required
        />

        <p className="vs-auth-footnote">{PASSWORD_RULES_HINT}</p>

        <Button type="submit" variant="primary" size="lg" disabled={submitting}>
          <KeyRound size={16} aria-hidden="true" />
          <span>{submitting ? 'Resetting...' : 'Reset Password'}</span>
        </Button>

        <Link to="/login" className="vs-auth-link vs-auth-back">
          Return to Sign In
        </Link>
      </form>
    </AuthLayout>
  );
}
