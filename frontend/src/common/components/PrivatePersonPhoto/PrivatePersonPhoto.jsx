import { useEffect, useState } from 'react';
import axios from 'axios';
import { User } from 'lucide-react';
import { getStoredAccessToken } from '../../../services/api';
import './PrivatePersonPhoto.css';

const API_ORIGIN = (import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api').replace(/\/api\/?$/, '');

export default function PrivatePersonPhoto({
  photoUrl,
  alt = 'Screened person',
  source = 'NONE',
  size = 38,
  rounded = 'circle',
  thumb = true,
  className = '',
}) {
  const [objectUrl, setObjectUrl] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!photoUrl) {
      return undefined;
    }
    let active = true;
    let localUrl = null;
    const controller = new AbortController();
    const token = getStoredAccessToken();
    const fullUrl = photoUrl.startsWith('http')
      ? photoUrl
      : `${API_ORIGIN}${photoUrl}${photoUrl.includes('?') ? '&' : '?'}${thumb ? 'thumb=1' : 'thumb=0'}`;

    axios
      .get(fullUrl, {
        responseType: 'blob',
        signal: controller.signal,
        withCredentials: true,
        headers: token ? { Authorization: `Bearer ${token}` } : {},
      })
      .then((res) => {
        if (!active) return;
        const blob = res.data instanceof Blob ? res.data : new Blob([res.data]);
        localUrl = URL.createObjectURL(blob);
        setFailed(false);
        setObjectUrl(localUrl);
      })
      .catch(() => {
        if (!active) return;
        setObjectUrl(null);
        setFailed(true);
      });

    return () => {
      active = false;
      controller.abort();
      if (localUrl) {
        URL.revokeObjectURL(localUrl);
      }
    };
  }, [photoUrl, thumb]);

  const shapeClass = rounded === 'square' ? 'is-square' : 'is-circle';
  const showImage = Boolean(photoUrl && objectUrl && !failed);
  const titleText =
    source === 'SELFIE'
      ? 'Submitted selfie (Face Verification)'
      : source === 'DOCUMENT_PORTRAIT'
        ? 'Document portrait (no selfie submitted)'
        : 'No person photograph available';

  return (
    <span
      className={`vs-person-photo ${shapeClass} ${className}`.trim()}
      style={{ width: size, height: size, minWidth: size, minHeight: size }}
      title={titleText}
    >
      {showImage ? (
        <img
          src={objectUrl}
          alt={alt}
          onError={() => setFailed(true)}
        />
      ) : (
        <User size={Math.max(14, Math.round(size * 0.48))} aria-hidden="true" />
      )}
    </span>
  );
}
