import { createContext, useCallback, useEffect, useMemo, useState } from 'react';
import {
  clearAuthTokens,
  getStoredAccessToken,
  getStoredRefreshToken,
  saveAuthTokens,
  USE_MOCK_AUTH,
} from '../services/api';
import {
  getOfficerProfile,
  loginOfficer,
  logoutOfficer,
  registerOfficer,
  updateOfficerProfileApi,
} from '../services/authService';

export const AuthContext = createContext(null);

const USER_STORAGE_KEY = 'verishield_officer_session';

function loadSavedOfficer() {
  try {
    const token = getStoredAccessToken() || getStoredRefreshToken();
    if (!token && !USE_MOCK_AUTH) {
      return null;
    }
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

  const persistUser = useCallback((nextUser, remember = true) => {
    setUser(nextUser);
    try {
      if (nextUser) {
        const serialized = JSON.stringify(nextUser);
        window.sessionStorage.setItem(USER_STORAGE_KEY, serialized);
        if (remember) {
          window.localStorage.setItem(USER_STORAGE_KEY, serialized);
        } else {
          window.localStorage.removeItem(USER_STORAGE_KEY);
        }
      } else {
        window.sessionStorage.removeItem(USER_STORAGE_KEY);
        window.localStorage.removeItem(USER_STORAGE_KEY);
      }
    } catch {
      // ignore storage quota errors
    }
  }, []);

  const login = useCallback(
    async ({ email, password, remember = true }) => {
      const response = await loginOfficer({ email, password });
      saveAuthTokens({
        accessToken: response.accessToken,
        refreshToken: response.refreshToken,
        remember,
      });
      setSessionExpired(false);
      persistUser(response.user, remember);
      return response.user;
    },
    [persistUser]
  );

  const register = useCallback(
    async ({ fullName, email, badgeNumber, password, confirmPassword, remember = true }) => {
      const response = await registerOfficer({
        fullName,
        email,
        badgeNumber,
        password,
        confirmPassword,
      });
      saveAuthTokens({
        accessToken: response.accessToken,
        refreshToken: response.refreshToken,
        remember,
      });
      setSessionExpired(false);
      persistUser(response.user, remember);
      return response.user;
    },
    [persistUser]
  );

  const clearSessionState = useCallback(() => {
    clearAuthTokens();
    persistUser(null);
  }, [persistUser]);

  const logout = useCallback(async () => {
    const refreshToken = getStoredRefreshToken();
    clearSessionState();
    try {
      if (refreshToken) {
        await logoutOfficer(refreshToken);
      }
    } catch {
      // Local session is already cleared even if token was already expired
    }
  }, [clearSessionState]);

  const updateOfficerProfile = useCallback(
    async (updates) => {
      if (!user) return null;
      const updated = await updateOfficerProfileApi(updates);
      const remember = Boolean(window.localStorage.getItem(USER_STORAGE_KEY));
      persistUser(updated, remember);
      return updated;
    },
    [user, persistUser]
  );

  useEffect(() => {
    if (USE_MOCK_AUTH) return;
    const token = getStoredAccessToken() || getStoredRefreshToken();
    if (!token) return;

    let cancelled = false;
    getOfficerProfile()
      .then((freshUser) => {
        if (!cancelled && freshUser) {
          const remember = Boolean(window.localStorage.getItem(USER_STORAGE_KEY));
          persistUser(freshUser, remember);
        }
      })
      .catch(() => {
        // Interceptor handles 401 refresh/expiry automatically
      });

    return () => {
      cancelled = true;
    };
  }, [persistUser]);

  useEffect(() => {
    const onExpired = () => {
      setSessionExpired(true);
      clearSessionState();
    };
    window.addEventListener('verishield:session-expired', onExpired);
    return () => window.removeEventListener('verishield:session-expired', onExpired);
  }, [clearSessionState]);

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
