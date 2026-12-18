import api, { USE_MOCK_DATA } from './api';

const OFFICERS_REGISTRY_KEY = 'verishield_officers_registry';
const RESET_TOKENS_KEY = 'verishield_reset_tokens';

const DEMO_OFFICER_PROFILE = {
  id: 'OFF-2025-041',
  name: 'Officer Tan',
  email: 'officer.tan@verishield.gov',
  designation: 'Senior Immigration Screening Officer',
  checkpoint: 'Terminal 3 — International Arrivals',
  badgeNumber: 'VS-BDR-4108',
  avatarUrl: '/assets/images/officer-tan.jpg',
};

function stripPassword(record) {
  if (!record) return null;
  const { password: _password, ...safeUser } = record;
  return safeUser;
}

function loadOfficersRegistry() {
  try {
    const raw = window.localStorage.getItem(OFFICERS_REGISTRY_KEY);
    const parsed = raw ? JSON.parse(raw) : [];
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveOfficersRegistry(records) {
  try {
    window.localStorage.setItem(OFFICERS_REGISTRY_KEY, JSON.stringify(records));
  } catch {
    // ignore storage quota errors
  }
}

function findRegisteredOfficer(email) {
  const normalized = String(email || '').trim().toLowerCase();
  if (!normalized) return null;
  return loadOfficersRegistry().find((item) => item.email.toLowerCase() === normalized) || null;
}

export async function loginOfficer({ email, password }) {
  if (USE_MOCK_DATA) {
    const normalized = String(email || '').trim().toLowerCase();
    if (!normalized || !password || password.length < 4) {
      throw new Error('Please enter valid officer credentials.');
    }

    const registered = findRegisteredOfficer(normalized);
    if (registered) {
      if (registered.password && registered.password !== password) {
        throw new Error('Invalid email or password.');
      }
      return {
        user: stripPassword(registered),
        accessToken: `demo-jwt-${registered.id}`,
        isSimulated: true,
      };
    }

    if (normalized === DEMO_OFFICER_PROFILE.email.toLowerCase()) {
      return {
        user: { ...DEMO_OFFICER_PROFILE },
        accessToken: 'demo-jwt-session-token',
        isSimulated: true,
      };
    }

    throw new Error('No officer account found for this email. Please sign up first.');
  }
  return api.post('/auth/login/', { email, password });
}

export async function registerOfficer({ fullName, email, badgeNumber, password }) {
  if (USE_MOCK_DATA) {
    const cleanName = String(fullName || '').trim();
    const normalizedEmail = String(email || '').trim().toLowerCase();
    const cleanBadge = String(badgeNumber || '').trim().toUpperCase();

    if (!cleanName || !normalizedEmail || !cleanBadge || !password || password.length < 4) {
      throw new Error('Please complete all required sign-up fields.');
    }

    if (
      findRegisteredOfficer(normalizedEmail) ||
      normalizedEmail === DEMO_OFFICER_PROFILE.email.toLowerCase()
    ) {
      throw new Error('An officer account with this email already exists. Please sign in.');
    }

    const newOfficer = {
      id: `OFF-${Date.now().toString().slice(-6)}`,
      name: cleanName,
      email: normalizedEmail,
      designation: 'Immigration Screening Officer',
      checkpoint: 'Terminal 3 — International Arrivals',
      badgeNumber: cleanBadge,
      avatarUrl: '/assets/images/officer-tan.jpg',
      password,
    };

    const registry = loadOfficersRegistry();
    saveOfficersRegistry([...registry, newOfficer]);

    return {
      user: stripPassword(newOfficer),
      accessToken: `demo-jwt-${newOfficer.id}`,
      isSimulated: true,
    };
  }

  return api.post('/auth/register/', {
    name: String(fullName || '').trim(),
    email: String(email || '').trim().toLowerCase(),
    badge_number: String(badgeNumber || '').trim(),
    password,
  });
}

export async function requestPasswordReset(email) {
  if (USE_MOCK_DATA) {
    const normalized = String(email || '').trim().toLowerCase();
    const exists =
      Boolean(findRegisteredOfficer(normalized)) ||
      normalized === DEMO_OFFICER_PROFILE.email.toLowerCase();

    if (!exists) {
      throw new Error('No officer account found for that email address.');
    }

    const token = `RST-${Math.random().toString(36).slice(2, 10).toUpperCase()}`;
    try {
      window.sessionStorage.setItem(
        RESET_TOKENS_KEY,
        JSON.stringify({ email: normalized, token, expiresAt: Date.now() + 15 * 60 * 1000 })
      );
    } catch {
      // ignore storage issues
    }

    return { ok: true, email: normalized, token, isSimulated: true };
  }
  return api.post('/auth/forgot-password/', { email });
}

export async function resetOfficerPassword({ email, token, newPassword }) {
  if (USE_MOCK_DATA) {
    const normalized = String(email || '').trim().toLowerCase();
    if (!normalized) {
      throw new Error('Please enter the officer email address for your account.');
    }
    if (!newPassword || newPassword.length < 4) {
      throw new Error('Password must be at least 4 characters long.');
    }

    try {
      const rawToken = window.sessionStorage.getItem(RESET_TOKENS_KEY);
      if (rawToken && token && token !== 'direct') {
        const parsed = JSON.parse(rawToken);
        if (parsed.email === normalized && parsed.token !== token) {
          throw new Error('Password reset link is invalid or expired.');
        }
        if (parsed.expiresAt && Date.now() > parsed.expiresAt) {
          throw new Error('Password reset link has expired. Please request a new one.');
        }
      }
    } catch (err) {
      if (err instanceof Error && err.message.includes('reset link')) {
        throw err;
      }
    }

    const registry = loadOfficersRegistry();
    const idx = registry.findIndex((item) => item.email.toLowerCase() === normalized);

    if (idx >= 0) {
      registry[idx] = { ...registry[idx], password: newPassword };
      saveOfficersRegistry(registry);
    } else if (normalized === DEMO_OFFICER_PROFILE.email.toLowerCase()) {
      saveOfficersRegistry([...registry, { ...DEMO_OFFICER_PROFILE, password: newPassword }]);
    } else {
      throw new Error('No officer account found for that email address.');
    }

    try {
      window.sessionStorage.removeItem(RESET_TOKENS_KEY);
    } catch {
      // ignore
    }

    return { ok: true, isSimulated: true };
  }
  return api.post('/auth/reset-password/', { email, token, password: newPassword });
}

export function persistProfileChangesInRegistry(updatedUser) {
  if (!USE_MOCK_DATA || !updatedUser?.email) return;
  const normalized = updatedUser.email.toLowerCase();
  const registry = loadOfficersRegistry();
  const idx = registry.findIndex((item) => item.email.toLowerCase() === normalized);
  if (idx >= 0) {
    registry[idx] = { ...registry[idx], ...stripPassword(updatedUser) };
    saveOfficersRegistry(registry);
  } else if (normalized === DEMO_OFFICER_PROFILE.email.toLowerCase()) {
    saveOfficersRegistry([...registry, { ...DEMO_OFFICER_PROFILE, ...stripPassword(updatedUser) }]);
  }
}

export async function getOfficerProfile() {
  if (USE_MOCK_DATA) {
    try {
      const saved =
        window.localStorage.getItem('verishield_officer_session') ||
        window.sessionStorage.getItem('verishield_officer_session');
      if (saved) return { ...JSON.parse(saved), isSimulated: true };
    } catch {
      // ignore
    }
    return { ...DEMO_OFFICER_PROFILE, isSimulated: true };
  }
  return api.get('/auth/profile/');
}
