import { useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, CheckCircle2, Mail } from 'lucide-react';
import AuthLayout from '../../common/layouts/AuthLayout';
import Input from '../../common/components/Input/Input';
import Button from '../../common/components/Button/Button';
import { isValidEmail } from '../../common/scripts/validation';
import { requestPasswordReset } from '../../services/authService';
import { FORGOT_PASSWORD_NOTE } from './ForgotPassword.js';
import './ForgotPassword.css';

export default function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [resetInfo, setResetInfo] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!isValidEmail(email)) {
      setError('Enter a valid officer email address.');
      return;
    }

    try {
      setSubmitting(true);
      const res = await requestPasswordReset(email);
      setResetInfo({ email: res.email || email.trim(), token: res.token || 'direct' });
    } catch (err) {
      setError(err.message || 'Unable to send reset link.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      heading="Forgot Password"
      subheading="Reset the password for your registered officer account"
    >
      {resetInfo ? (
        <div className="vs-forgot-success">
          <CheckCircle2 size={34} className="ok" aria-hidden="true" />
          <h3>Reset Link Ready</h3>
          <p>
            Password recovery verified for <strong>{resetInfo.email}</strong>. Continue below to set your new password.
          </p>
          <div className="vs-forgot-actions">
            <Link
              to={`/reset-password?email=${encodeURIComponent(resetInfo.email)}&token=${encodeURIComponent(resetInfo.token)}`}
              className="vs-auth-link"
            >
              Continue to Reset Password &rarr;
            </Link>
            <Link to="/login" className="vs-auth-link">
              <ArrowLeft size={14} aria-hidden="true" /> Return to Sign In
            </Link>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit} className="vs-auth-form" noValidate>
          {error && <div className="vs-auth-alert is-error" role="alert">{error}</div>}
          <Input
            label="Registered Officer Email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="officer.tan@verishield.gov"
            required
          />
          <Button type="submit" variant="primary" size="lg" disabled={submitting}>
            <Mail size={16} aria-hidden="true" />
            <span>{submitting ? 'Verifying...' : 'Send Reset Link'}</span>
          </Button>
          <p className="vs-auth-footnote">{FORGOT_PASSWORD_NOTE}</p>
          <Link to="/login" className="vs-auth-link vs-auth-back">
            <ArrowLeft size={14} aria-hidden="true" /> Back to Sign In
          </Link>
        </form>
      )}
    </AuthLayout>
  );
}
