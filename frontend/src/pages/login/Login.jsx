import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { Eye, EyeOff, Lock, UserPlus } from 'lucide-react';
import AuthLayout from '../../common/layouts/AuthLayout';
import Input from '../../common/components/Input/Input';
import Button from '../../common/components/Button/Button';
import { useAuth } from '../../hooks/useAuth';
import { useScreening } from '../../hooks/useScreening';
import PasswordStrengthMeter from '../../common/components/PasswordStrengthMeter/PasswordStrengthMeter';
import { isValidEmail, validateStrongPassword } from '../../common/scripts/validation';
import { DEMO_LOGIN_HINT } from './Login.js';
import './Login.css';

export default function Login({ initialMode = 'signin' }) {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { login, register, sessionExpired } = useAuth();
  const { addToast } = useScreening();

  const [mode, setMode] = useState(initialMode); // 'signin' | 'signup'
  const [email, setEmail] = useState(DEMO_LOGIN_HINT.email);
  const [password, setPassword] = useState('');
  const [showPassword, setShowPassword] = useState(false);
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  // Officer sign-up fields
  const [signUpName, setSignUpName] = useState('');
  const [signUpEmail, setSignUpEmail] = useState('');
  const [signUpBadgeId, setSignUpBadgeId] = useState('');
  const [signUpPassword, setSignUpPassword] = useState('');
  const [signUpConfirmPassword, setSignUpConfirmPassword] = useState('');
  const [showSignUpPassword, setShowSignUpPassword] = useState(false);

  const nextRoute = searchParams.get('next') || '/dashboard';

  const handleSignInSubmit = async (event) => {
    event.preventDefault();
    setError('');
    if (!isValidEmail(email)) {
      setError('Please enter a valid officer email address.');
      return;
    }
    if (!password) {
      setError('Please enter your password.');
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

  const handleSignUpSubmit = async (event) => {
    event.preventDefault();
    setError('');
    if (!signUpName.trim()) {
      setError('Please enter your full official name.');
      return;
    }
    if (!isValidEmail(signUpEmail)) {
      setError('Please enter your official agency email address.');
      return;
    }
    if (!signUpBadgeId.trim()) {
      setError('Please enter your agency badge or reference ID.');
      return;
    }
    const passwordError = validateStrongPassword(signUpPassword);
    if (passwordError) {
      setError(passwordError);
      return;
    }
    if (signUpPassword !== signUpConfirmPassword) {
      setError('Passwords do not match.');
      return;
    }

    try {
      setSubmitting(true);
      await register({
        fullName: signUpName,
        email: signUpEmail,
        badgeNumber: signUpBadgeId,
        password: signUpPassword,
        confirmPassword: signUpConfirmPassword,
        remember: true,
      });
      addToast({
        type: 'success',
        title: 'Account Created',
        message: 'Your officer account is ready. Welcome to VeriShield AI.',
      });
      navigate(nextRoute, { replace: true });
    } catch (err) {
      setError(err.message || 'Sign up failed.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AuthLayout
      heading={mode === 'signin' ? 'Officer Access' : 'Create Officer Account'}
      subheading={
        mode === 'signin'
          ? 'Sign in to the VeriShield AI border screening workspace'
          : 'Register your officer credentials to access the screening workspace'
      }
    >
      {/* Segmented Sign In / Sign Up Switcher */}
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
          aria-selected={mode === 'signup'}
          className={`vs-login-tab ${mode === 'signup' ? 'is-active' : ''}`}
          onClick={() => {
            setMode('signup');
            setError('');
          }}
        >
          <UserPlus size={14} aria-hidden="true" />
          <span>Sign Up</span>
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
            Demo officer: <strong>{DEMO_LOGIN_HINT.email}</strong> or create a new account in Sign Up.
          </p>
        </form>
      ) : (
        <form onSubmit={handleSignUpSubmit} className="vs-auth-form" noValidate>
          <Input
            label="Officer Full Name"
            value={signUpName}
            onChange={(e) => setSignUpName(e.target.value)}
            placeholder="e.g., Inspector Kavita Nair"
            autoComplete="name"
            required
          />

          <Input
            label="Official Agency Email"
            type="email"
            value={signUpEmail}
            onChange={(e) => setSignUpEmail(e.target.value)}
            placeholder="name@border-agency.gov"
            autoComplete="email"
            required
          />

          <Input
            label="Badge / Officer ID"
            value={signUpBadgeId}
            onChange={(e) => setSignUpBadgeId(e.target.value)}
            placeholder="e.g., VS-SUP-9042"
            required
          />

          <div className="vs-password-field">
            <Input
              label="Password"
              type={showSignUpPassword ? 'text' : 'password'}
              value={signUpPassword}
              onChange={(e) => setSignUpPassword(e.target.value)}
              placeholder="Create password (min 8 characters)"
              autoComplete="new-password"
              required
            />
            <button
              type="button"
              className="vs-password-toggle"
              onClick={() => setShowSignUpPassword((p) => !p)}
              aria-label={showSignUpPassword ? 'Hide password' : 'Show password'}
            >
              {showSignUpPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>

          <PasswordStrengthMeter password={signUpPassword} />

          <Input
            label="Confirm Password"
            type={showSignUpPassword ? 'text' : 'password'}
            value={signUpConfirmPassword}
            onChange={(e) => setSignUpConfirmPassword(e.target.value)}
            placeholder="Re-enter password"
            autoComplete="new-password"
            required
          />

          <Button type="submit" variant="primary" size="lg" disabled={submitting}>
            <UserPlus size={16} aria-hidden="true" />
            <span>{submitting ? 'Creating Account...' : 'Create Account'}</span>
          </Button>

          <p className="vs-auth-footnote">
            Create an officer account to sign in immediately and save your credentials.
          </p>
        </form>
      )}
    </AuthLayout>
  );
}
