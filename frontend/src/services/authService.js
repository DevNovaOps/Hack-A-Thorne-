import api, { USE_MOCK_AUTH } from './api';

const DEMO_OFFICER_PROFILE = {
  id: 'OFF-2025-041',
  name: 'Officer Tan',
  full_name: 'Officer Tan',
  email: 'officer.tan@verishield.gov',
  designation: 'Senior Immigration Screening Officer',
  checkpoint: 'Terminal 3 — International Arrivals',
  badgeNumber: 'VS-BDR-4108',
  avatarUrl: '/assets/images/officer-tan.jpg',
};

export function normalizeUser(rawUser) {
  if (!rawUser) return null;
  const fullName = rawUser.full_name || rawUser.name || 'Officer';
  return {
    ...rawUser,
    name: fullName,
    full_name: fullName,
    designation: rawUser.designation || 'Immigration Screening Officer',
    checkpoint: rawUser.checkpoint || 'Terminal 3 — International Arrivals',
    badgeNumber: rawUser.badge_number || rawUser.badgeNumber || 'VS-BDR-4108',
    avatarUrl: rawUser.avatarUrl || '/assets/images/officer-tan.jpg',
  };
}

export async function registerOfficer({
  fullName,
  email,
  badgeNumber,
  password,
  confirmPassword,
}) {
  if (USE_MOCK_AUTH) {
    return {
      user: normalizeUser({
        ...DEMO_OFFICER_PROFILE,
        full_name: fullName,
        email,
        badge_number: badgeNumber,
      }),
      accessToken: 'demo-jwt-session-token',
      refreshToken: 'demo-jwt-refresh-token',
      isSimulated: true,
    };
  }
  const res = await api.post('/auth/register/', {
    full_name: String(fullName || '').trim(),
    email: String(email || '').trim().toLowerCase(),
    badge_number: String(badgeNumber || '').trim(),
    password,
    confirm_password: confirmPassword ?? password,
  });
  const payload = res.data || res;
  return {
    user: normalizeUser(payload.user),
    accessToken: payload.access,
    refreshToken: payload.refresh,
  };
}

export async function loginOfficer({ email, password }) {
  if (USE_MOCK_AUTH) {
    if (!email || !password || password.length < 4) {
      throw new Error('Please enter valid officer credentials.');
    }
    return {
      user: normalizeUser({ ...DEMO_OFFICER_PROFILE, email }),
      accessToken: 'demo-jwt-session-token',
      refreshToken: 'demo-jwt-refresh-token',
      isSimulated: true,
    };
  }
  const res = await api.post('/auth/login/', {
    email: String(email || '').trim().toLowerCase(),
    password,
  });
  const payload = res.data || res;
  return {
    user: normalizeUser(payload.user),
    accessToken: payload.access,
    refreshToken: payload.refresh,
  };
}

export async function logoutOfficer(refreshToken) {
  if (USE_MOCK_AUTH || !refreshToken) {
    return { ok: true };
  }
  return api.post('/auth/logout/', { refresh: refreshToken });
}

export async function requestPasswordReset(email) {
  if (USE_MOCK_AUTH) {
    return { ok: true, email, isSimulated: true };
  }
  return api.post('/auth/forgot-password/', {
    email: String(email || '').trim().toLowerCase(),
  });
}

export async function resetOfficerPassword({ uid, token, newPassword, confirmPassword }) {
  if (USE_MOCK_AUTH) {
    return { ok: true, isSimulated: true };
  }
  return api.post('/auth/reset-password/', {
    uid,
    token,
    new_password: newPassword,
    confirm_password: confirmPassword ?? newPassword,
  });
}

export async function getOfficerProfile() {
  if (USE_MOCK_AUTH) {
    return normalizeUser({ ...DEMO_OFFICER_PROFILE, isSimulated: true });
  }
  const res = await api.get('/auth/me/');
  const payload = res.data || res;
  return normalizeUser(payload.user || payload);
}

export async function updateOfficerProfileApi(updates) {
  if (USE_MOCK_AUTH) {
    return normalizeUser({ ...DEMO_OFFICER_PROFILE, ...updates, isSimulated: true });
  }
  const body = {};
  if (updates.name !== undefined || updates.full_name !== undefined) {
    body.full_name = updates.full_name ?? updates.name;
  }
  if (updates.checkpoint !== undefined) {
    body.checkpoint = updates.checkpoint;
  }
  if (updates.designation !== undefined) {
    body.designation = updates.designation;
  }
  if (updates.badgeNumber !== undefined || updates.badge_number !== undefined) {
    body.badge_number = updates.badge_number ?? updates.badgeNumber;
  }
  const res = await api.patch('/auth/me/', body);
  const payload = res.data || res;
  return normalizeUser(payload.user || payload);
}

export async function changeOfficerPassword({ currentPassword, newPassword, confirmPassword }) {
  if (USE_MOCK_AUTH) {
    return { ok: true, isSimulated: true };
  }
  return api.post('/auth/change-password/', {
    current_password: currentPassword,
    new_password: newPassword,
    confirm_password: confirmPassword,
  });
}
