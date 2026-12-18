import { createContext, useCallback, useEffect, useMemo, useState } from 'react';
import {
  loginOfficer,
  persistProfileChangesInRegistry,
  registerOfficer,
} from '../services/authService';

export const AuthContext = createContext(null);

const USER_STORAGE_KEY = 'verishield_officer_session';
const TOKEN_STORAGE_KEY = 'verishield_access_token';

function loadSavedOfficer() {
  try {
    const raw =
      window.localStorage.getItem(USER_STORAGE_KEY) ||
      window.sessionStorage.getItem(USER_STORAGE_KEY);
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

export function AuthProvider({ children }) {
  const [user, setUser] = useState(loadSavedOfficer);
  const [sessionExpired, setSessionExpired] = useState(false);

  const persistSession = useCallback((response, remember = true) => {
    setUser(response.user);
    setSessionExpired(false);
    try {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, response.accessToken);
      window.sessionStorage.setItem(USER_STORAGE_KEY, JSON.stringify(response.user));
      if (remember) {
        window.localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(response.user));
      } else {
        window.localStorage.removeItem(USER_STORAGE_KEY);
      }
    } catch {
      // ignore storage quota errors
    }
    return response.user;
  }, []);

  const login = useCallback(
    async ({ email, password, remember = true }) => {
      const response = await loginOfficer({ email, password });
      return persistSession(response, remember);
    },
    [persistSession]
  );

  const register = useCallback(
    async ({ fullName, email, badgeNumber, password, remember = true }) => {
      const response = await registerOfficer({ fullName, email, badgeNumber, password });
      return persistSession(response, remember);
    },
    [persistSession]
  );

  const logout = useCallback(() => {
    setUser(null);
    try {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
      window.sessionStorage.removeItem(USER_STORAGE_KEY);
      window.localStorage.removeItem(USER_STORAGE_KEY);
    } catch {
      // ignore
    }
  }, []);

  const updateOfficerProfile = useCallback(
    (updates) => {
      if (!user) return;
      const updated = { ...user, ...updates };
      setUser(updated);
      persistProfileChangesInRegistry(updated);
      try {
        window.sessionStorage.setItem(USER_STORAGE_KEY, JSON.stringify(updated));
        if (window.localStorage.getItem(USER_STORAGE_KEY)) {
          window.localStorage.setItem(USER_STORAGE_KEY, JSON.stringify(updated));
        }
      } catch {
        // ignore
      }
    },
    [user]
  );

  useEffect(() => {
    const onExpired = () => {
      setSessionExpired(true);
      logout();
    };
    window.addEventListener('verishield:session-expired', onExpired);
    return () => window.removeEventListener('verishield:session-expired', onExpired);
  }, [logout]);

  const value = useMemo(
    () => ({
      user,
      isAuthenticated: Boolean(user),
      sessionExpired,
      login,
      register,
      logout,
      updateOfficerProfile,
    }),
    [user, sessionExpired, login, register, logout, updateOfficerProfile]
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}
