import api, { USE_MOCK_DATA } from './api';

const DEMO_OFFICER_PROFILE = {
  id: 'OFF-2025-041',
  name: 'Officer Tan',
  email: 'officer.tan@verishield.gov',
  designation: 'Senior Immigration Screening Officer',
  checkpoint: 'Terminal 3 — International Arrivals',
  badgeNumber: 'VS-BDR-4108',
  avatarUrl: '/assets/images/officer-tan.jpg',
};

export async function loginOfficer({ email, password }) {
  if (USE_MOCK_DATA) {
    if (!email || !password || password.length < 4) {
      throw new Error('Please enter valid officer credentials.');
    }
    return {
      user: { ...DEMO_OFFICER_PROFILE, email },
      accessToken: 'demo-jwt-session-token',
      isSimulated: true,
    };
  }
  return api.post('/auth/login/', { email, password });
}

export async function registerOfficer({ fullName, email, badgeNumber, password }) {
  if (USE_MOCK_DATA) {
    if (!fullName?.trim() || !email?.trim() || !password || password.length < 4) {
      throw new Error('Please complete all required registration fields.');
    }
    return {
      user: {
        ...DEMO_OFFICER_PROFILE,
        id: `OFF-${Date.now().toString().slice(-6)}`,
        name: fullName.trim(),
        email: email.trim(),
        badgeNumber: badgeNumber?.trim() || DEMO_OFFICER_PROFILE.badgeNumber,
      },
      accessToken: 'demo-jwt-session-token',
      isSimulated: true,
    };
  }
  return api.post('/auth/register/', {
    name: fullName.trim(),
    email: email.trim(),
    badge_number: badgeNumber?.trim() || '',
    password,
  });
}

export async function requestPasswordReset(email) {
  if (USE_MOCK_DATA) {
    return { ok: true, email, isSimulated: true };
  }
  return api.post('/auth/forgot-password/', { email });
}

export async function resetOfficerPassword({ token, newPassword }) {
  if (USE_MOCK_DATA) {
    return { ok: true, isSimulated: true };
  }
  return api.post('/auth/reset-password/', { token, password: newPassword });
}

export async function getOfficerProfile() {
  if (USE_MOCK_DATA) {
    return { ...DEMO_OFFICER_PROFILE, isSimulated: true };
  }
  return api.get('/auth/profile/');
}
