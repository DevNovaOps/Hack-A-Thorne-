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
  const [sent, setSent] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    if (!isValidEmail(email)) {
      setError('Enter a valid officer email address.');
      return;
    }
    try {
      setSubmitting(true);
      await requestPasswordReset(email);
      setSent(true);
    } catch (err) {
      setError(err.message || 'Unable to send reset instructions.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      heading="Forgot Password"
      subheading="Request a secure password reset link for your officer account"
    >
      {sent ? (
        <div className="vs-forgot-success">
          <CheckCircle2 size={34} className="ok" aria-hidden="true" />
          <h3>Reset Link Sent</h3>
          <p>
            If an officer account exists for <strong>{email}</strong>, recovery instructions have been dispatched.
          </p>
          <div className="vs-forgot-actions">
            <Link to="/reset-password" className="vs-auth-link">
              Continue to Reset Password Demo &rarr;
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
            <span>{submitting ? 'Sending...' : 'Send Reset Link'}</span>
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
