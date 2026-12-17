export function isValidEmail(email) {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(String(email || '').trim());
}

export function getPasswordStrength(password = '') {
  let score = 0;
  if (password.length >= 8) score += 1;
  if (/[A-Z]/.test(password)) score += 1;
  if (/[0-9]/.test(password)) score += 1;
  if (/[^A-Za-z0-9]/.test(password)) score += 1;

  if (score <= 1) return { label: 'Weak', level: 1, color: 'var(--danger)' };
  if (score === 2) return { label: 'Fair', level: 2, color: 'var(--warning)' };
  if (score === 3) return { label: 'Good', level: 3, color: 'var(--cyan)' };
  return { label: 'Strong', level: 4, color: 'var(--success)' };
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
