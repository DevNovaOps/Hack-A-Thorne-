import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { CheckCircle2, Eye, EyeOff, Lock, UserPlus } from 'lucide-react';
import AuthLayout from '../../common/layouts/AuthLayout';
import Input from '../../common/components/Input/Input';
import Button from '../../common/components/Button/Button';
import { useAuth } from '../../hooks/useAuth';
import { useScreening } from '../../hooks/useScreening';
import { isValidEmail } from '../../common/scripts/validation';
import { DEMO_LOGIN_HINT } from './Login.js';
import './Login.css';

export default function Login() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { login, sessionExpired } = useAuth();
  const { addToast } = useScreening();

  const [mode, setMode] = useState('signin'); // 'signin' | 'request'
  const [email, setEmail] = useState(DEMO_LOGIN_HINT.email);
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Admin-provisioned officer access request fields (no public registration)
  const [reqName, setReqName] = useState('');
  const [reqEmail, setReqEmail] = useState('');
  const [reqBadgeId, setReqBadgeId] = useState('');
  const [requestSubmitted, setRequestSubmitted] = useState(false);

  const nextRoute = searchParams.get('next') || '/dashboard';

  const handleSignInSubmit = async (event) => {
    event.preventDefault();
    setError('');
    if (!isValidEmail(email)) {
      setError('Please enter a valid officer email address.');
      return;
    }
    if (!password || password.length < 4) {
      setError('Please enter your password (minimum 4 characters for demo mode).');
      return;
    }

    try {
      setSubmitting(true);
      await login({ email, password, remember });
      addToast({
        type: 'success',
        title: 'Authenticated',
        message: 'Welcome to VeriShield AI Officer Workspace.',
      });
      navigate(nextRoute, { replace: true });
    } catch (err) {
      setError(err.message || 'Sign in failed.');
    } finally {
      setSubmitting(false);
    }
  };

  const handleRequestSubmit = (event) => {
    event.preventDefault();
    setError('');
    if (!reqName.trim()) {
      setError('Please enter your full official name.');
      return;
    }
    if (!isValidEmail(reqEmail)) {
      setError('Please enter your official agency email address.');
      return;
    }
    if (!reqBadgeId.trim()) {
      setError('Please enter your agency badge or supervisor reference ID.');
      return;
    }
    setRequestSubmitted(true);
    addToast({
      type: 'success',
      title: 'Access Request Logged',
      message: 'Provisioning request queued for security administrator review.',
    });
  };

  return (
    <AuthLayout
      heading={mode === 'signin' ? 'Officer Access' : 'Request Officer Account'}
      subheading={
        mode === 'signin'
          ? 'Sign in to the VeriShield AI border screening workspace'
          : 'Officer credentials are provisioned exclusively by authorized administrators'
      }
    >
      {/* Segmented Sign In / Request Access Switcher */}
      <div className="vs-login-tabs" role="tablist" aria-label="Authentication mode">
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'signin'}
          className={`vs-login-tab ${mode === 'signin' ? 'is-active' : ''}`}
          onClick={() => {
            setMode('signin');
            setError('');
          }}
        >
          <Lock size={14} aria-hidden="true" />
          <span>Sign In</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={mode === 'request'}
          className={`vs-login-tab ${mode === 'request' ? 'is-active' : ''}`}
          onClick={() => {
            setMode('request');
            setError('');
            setRequestSubmitted(false);
          }}
        >
          <UserPlus size={14} aria-hidden="true" />
          <span>Request Access</span>
        </button>
      </div>

      {sessionExpired && mode === 'signin' && (
        <div className="vs-auth-alert is-warn" role="alert">
          Your previous session expired. Please sign in again.
        </div>
      )}

      {error && (
        <div className="vs-auth-alert is-error" role="alert">
          {error}
        </div>
      )}

      {mode === 'signin' ? (
        <form onSubmit={handleSignInSubmit} className="vs-auth-form" noValidate>
          <Input
            label="Officer Email"
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="officer.tan@verishield.gov"
            autoComplete="username"
            required
          />

          <div className="vs-password-field">
            <Input
              label="Password"
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              autoComplete="current-password"
              required
            />
            <button
              type="button"
              className="vs-password-toggle"
              onClick={() => setShowPassword((p) => !p)}
              aria-label={showPassword ? 'Hide password' : 'Show password'}
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>

          <div className="vs-auth-row">
            <label className="vs-toggle-check">
              <input
                type="checkbox"
                checked={remember}
                onChange={(e) => setRemember(e.target.checked)}
              />
              <span>Remember me</span>
            </label>
            <Link to="/forgot-password" className="vs-auth-link">
              Forgot password?
            </Link>
          </div>

          <Button type="submit" variant="primary" size="lg" disabled={submitting}>
            <Lock size={16} aria-hidden="true" />
            <span>{submitting ? 'Signing in...' : 'Sign In'}</span>
          </Button>

          <p className="vs-auth-footnote">
            Public self-registration is disabled. Accounts are issued by authorized administrators.
          </p>
        </form>
      ) : requestSubmitted ? (
        <div className="vs-request-success">
          <CheckCircle2 size={36} className="ok" aria-hidden="true" />
          <h3>Provisioning Request Logged</h3>
          <p>
            Your access request for <strong>{reqEmail}</strong> has been forwarded to Border Security Administration for verification.
          </p>
          <Button variant="secondary" onClick={() => setMode('signin')}>
            Return to Officer Sign In
          </Button>
        </div>
      ) : (
        <form onSubmit={handleRequestSubmit} className="vs-auth-form" noValidate>
          <Input
            label="Officer Full Name"
            value={reqName}
            onChange={(e) => setReqName(e.target.value)}
            placeholder="e.g., Inspector Kavita Nair"
            required
          />

          <Input
            label="Official Agency Email"
            type="email"
            value={reqEmail}
            onChange={(e) => setReqEmail(e.target.value)}
            placeholder="name@border-agency.gov"
            required
          />

          <Input
            label="Badge / Supervisor Reference ID"
            value={reqBadgeId}
            onChange={(e) => setReqBadgeId(e.target.value)}
            placeholder="e.g., VS-SUP-9042"
            required
          />

          <Button type="submit" variant="primary" size="lg">
            <UserPlus size={16} aria-hidden="true" />
            <span>Submit Access Request</span>
          </Button>

          <p className="vs-auth-footnote">
            Requests require administrator approval; no immediate public account is created.
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
