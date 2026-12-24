import { useEffect, useState } from 'react';
import { useLocation } from 'react-router-dom';
import { useTheme } from '../../../hooks/useTheme';
import BlobCursor from './BlobCursor';

const FINE_POINTER_QUERY = '(hover: hover) and (pointer: fine)';

export default function ThemeBlobCursor() {
  const { isDark } = useTheme();
  const { pathname } = useLocation();
  const isAuthPage = pathname === '/login' || pathname === '/signup';
  const [enabled, setEnabled] = useState(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return true;
    return window.matchMedia(FINE_POINTER_QUERY).matches;
  });

  useEffect(() => {
    if (!window.matchMedia) return undefined;
    const media = window.matchMedia(FINE_POINTER_QUERY);
    const onChange = (event) => setEnabled(event.matches);
    media.addEventListener('change', onChange);
    return () => media.removeEventListener('change', onChange);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle('is-auth-cursor-page', isAuthPage);
    return () => {
      document.documentElement.classList.remove('is-auth-cursor-page');
    };
  }, [isAuthPage]);

  if (!enabled) return null;

  return (
    <BlobCursor
      className="vs-blob-cursor no-print"
      material="chrome"
      color={isDark ? '#38BDF8' : '#075BEE'}
      blend={isDark ? 'screen' : 'multiply'}
      size={54}
      morph={0.18}
      morphSpeed={0.35}
      depth={0.95}
      trail={10}
      lag={0.42}
      goo={0.92}
      stretch={0.55}
      wobble={0.85}
      drip={0}
      shine={isDark ? 1 : 0.95}
      splash={true}
      splashCount={5}
      splashSpeed={0.45}
      splashSize={0.42}
      splashGravity={0}
      regrow={0.6}
      shadow={false}
      hideCursor={true}
    />
  );
}
