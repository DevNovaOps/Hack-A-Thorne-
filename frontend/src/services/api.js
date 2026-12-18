import axios from 'axios';

export const USE_MOCK_AUTH = import.meta.env.VITE_USE_MOCK_AUTH === 'true';
export const USE_MOCK_DOCS_SCREENINGS = import.meta.env.VITE_USE_MOCK_DOCS_SCREENINGS === 'true';
export const USE_MOCK_DATA = import.meta.env.VITE_USE_MOCK_DATA !== 'false';

export const ACCESS_TOKEN_KEY = 'verishield_access_token';
export const REFRESH_TOKEN_KEY = 'verishield_refresh_token';

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api';

export function getStoredAccessToken() {
  try {
    return (
      window.sessionStorage.getItem(ACCESS_TOKEN_KEY) ||
      window.localStorage.getItem(ACCESS_TOKEN_KEY) ||
      null
    );
  } catch {
    return null;
  }
}

export function getStoredRefreshToken() {
  try {
    return (
      window.sessionStorage.getItem(REFRESH_TOKEN_KEY) ||
      window.localStorage.getItem(REFRESH_TOKEN_KEY) ||
      null
    );
  } catch {
    return null;
  }
}

export function saveAuthTokens({ accessToken, refreshToken, remember = true }) {
  try {
    if (accessToken) {
      window.sessionStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
      if (remember) {
        window.localStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
      } else {
        window.localStorage.removeItem(ACCESS_TOKEN_KEY);
      }
    }
    if (refreshToken) {
      window.sessionStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
      if (remember) {
        window.localStorage.setItem(REFRESH_TOKEN_KEY, refreshToken);
      } else {
        window.localStorage.removeItem(REFRESH_TOKEN_KEY);
      }
    }
  } catch {
    // ignore storage quota errors
  }
}

export function clearAuthTokens() {
  try {
    window.sessionStorage.removeItem(ACCESS_TOKEN_KEY);
    window.sessionStorage.removeItem(REFRESH_TOKEN_KEY);
    window.localStorage.removeItem(ACCESS_TOKEN_KEY);
    window.localStorage.removeItem(REFRESH_TOKEN_KEY);
  } catch {
    // ignore storage errors
  }
}

const api = axios.create({
  baseURL: API_BASE_URL,
  timeout: 12000,
  headers: {
    'Content-Type': 'application/json',
  },
  withCredentials: true,
});

api.interceptors.request.use(
  (config) => {
    if (typeof FormData !== 'undefined' && config.data instanceof FormData) {
      delete config.headers['Content-Type'];
    }
    const token = getStoredAccessToken();
    if (token) {
      config.headers.Authorization = `Bearer ${token}`;
    }
    return config;
  },
  (error) => Promise.reject(error)
);

let refreshPromise = null;

async function attemptTokenRefresh() {
  const refresh = getStoredRefreshToken();
  if (!refresh) {
    throw new Error('No refresh token available.');
  }
  const response = await axios.post(
    `${API_BASE_URL}/auth/token/refresh/`,
    { refresh },
    {
      headers: { 'Content-Type': 'application/json' },
      withCredentials: true,
    }
  );
  const tokens = response.data?.data || response.data;
  const newAccess = tokens?.access;
  const newRefresh = tokens?.refresh || refresh;
  if (!newAccess) {
    throw new Error('Failed to refresh access token.');
  }
  const remember = Boolean(window.localStorage.getItem(REFRESH_TOKEN_KEY));
  saveAuthTokens({ accessToken: newAccess, refreshToken: newRefresh, remember });
  return newAccess;
}

const AUTH_SKIP_REFRESH_PATHS = ['/auth/login/', '/auth/register/', '/auth/token/refresh/'];

api.interceptors.response.use(
  (response) => response.data,
  async (error) => {
    const originalRequest = error.config;
    const status = error.response?.status;
    const requestUrl = originalRequest?.url || '';
    const shouldSkipRefresh = AUTH_SKIP_REFRESH_PATHS.some((path) => requestUrl.includes(path));

    if (status === 401 && originalRequest && !originalRequest._retry && !shouldSkipRefresh) {
      originalRequest._retry = true;
      try {
        if (!refreshPromise) {
          refreshPromise = attemptTokenRefresh().finally(() => {
            refreshPromise = null;
          });
        }
        const newAccessToken = await refreshPromise;
        originalRequest.headers.Authorization = `Bearer ${newAccessToken}`;
        return api(originalRequest);
      } catch {
        clearAuthTokens();
        window.dispatchEvent(new CustomEvent('verishield:session-expired'));
      }
    } else if (status === 401 && !shouldSkipRefresh) {
      clearAuthTokens();
      window.dispatchEvent(new CustomEvent('verishield:session-expired'));
    }

    return Promise.reject({
      status: status || 500,
      message:
        error.response?.data?.message ||
        error.response?.data?.detail ||
        error.message ||
        'Network error communicating with VeriShield API.',
      errors: error.response?.data?.errors || {},
    });
  }
);

export default api;
