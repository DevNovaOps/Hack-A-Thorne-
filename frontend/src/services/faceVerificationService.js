import api from './api';

export async function verifyFaceForScreening(
  screeningId,
  { selfieBlob, filename = 'selfie.jpg', consentGiven = false, captureSource = 'upload', page = 1 }
) {
  const form = new FormData();
  form.append('selfie', selfieBlob, filename);
  form.append('consent_given', consentGiven ? 'true' : 'false');
  form.append('capture_source', captureSource);
  form.append('page', String(page));
  const res = await api.post(
    `/face-verification/screenings/${encodeURIComponent(screeningId)}/verify/`,
    form,
    {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
    }
  );
  return res?.data || res;
}

export async function fetchFaceVerificationResults(screeningId) {
  const res = await api.get(
    `/face-verification/screenings/${encodeURIComponent(screeningId)}/results/`
  );
  return res?.data || res;
}

export async function fetchFaceVerificationDetail(verificationId) {
  const res = await api.get(
    `/face-verification/${encodeURIComponent(verificationId)}/`
  );
  return res?.data || res;
}

export async function fetchPrivateSelfieBlobUrl(verificationId) {
  const blob = await api.get(
    `/face-verification/${encodeURIComponent(verificationId)}/selfie/`,
    { responseType: 'blob' }
  );
  return URL.createObjectURL(blob);
}

export async function submitFaceVerificationReview(verificationId, { decision, notes = '' }) {
  const res = await api.post(
    `/face-verification/${encodeURIComponent(verificationId)}/review/`,
    { decision, notes }
  );
  return res?.data || res;
}
