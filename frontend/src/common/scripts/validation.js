export function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || '').trim());
}

export function getPasswordChecks(password = '') {
  return {
    minLength: password.length >= 8,
    hasUpper: /[A-Z]/.test(password),
    hasLower: /[a-z]/.test(password),
    hasNumber: /[0-9]/.test(password),
    hasSpecial: /[^A-Za-z0-9]/.test(password),
  };
}

export function getPasswordStrength(password = '') {
  const checks = getPasswordChecks(password);
  const passed = Object.values(checks).filter(Boolean).length;
  const percent = password ? Math.round((passed / 5) * 100) : 0;

  if (passed <= 2) {
    return { label: 'Weak', level: 1, percent: Math.max(percent, password ? 20 : 0), color: 'var(--danger)', checks };
  }
  if (passed === 3) {
    return { label: 'Fair', level: 2, percent, color: 'var(--warning)', checks };
  }
  if (passed === 4) {
    return { label: 'Good', level: 3, percent, color: 'var(--cyan)', checks };
  }
  return { label: 'Strong', level: 4, percent: 100, color: 'var(--success)', checks };
}

export function validateStrongPassword(password = '') {
  const checks = getPasswordChecks(password);
  if (!checks.minLength) return 'Password must be at least 8 characters long.';
  if (!checks.hasUpper) return 'Password must include at least one uppercase letter.';
  if (!checks.hasLower) return 'Password must include at least one lowercase letter.';
  if (!checks.hasNumber) return 'Password must include at least one number.';
  if (!checks.hasSpecial) return 'Password must include at least one special character.';
  return '';
}

export const ALLOWED_DOCUMENT_TYPES = ['image/jpeg', 'image/jpg', 'image/png', 'application/pdf'];
export const ALLOWED_DOCUMENT_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.pdf'];
export const MAX_DOCUMENT_SIZE_BYTES = 10 * 1024 * 1024; // 10 MB

export function validateScreeningFile(file) {
  if (!file) return { valid: false, error: 'Please select a file to upload.' };
  const ext = `.${file.name.split('.').pop()?.toLowerCase()}`;
  if (!ALLOWED_DOCUMENT_EXTENSIONS.includes(ext) && !ALLOWED_DOCUMENT_TYPES.includes(file.type)) {
    return {
      valid: false,
      error: 'Unsupported format. Please upload JPG, JPEG, PNG, or PDF files.',
    };
  }
  if (file.size > MAX_DOCUMENT_SIZE_BYTES) {
    return {
      valid: false,
      error: 'File exceeds the 10 MB maximum upload limit.',
    };
  }
  return { valid: true, error: null };
}
