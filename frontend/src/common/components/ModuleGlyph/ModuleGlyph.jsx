import './ModuleGlyph.css';

export default function ModuleGlyph({ kind = 'ocr', variant = 'neon' }) {
  return (
    <span className={`vs-glyph vs-glyph--${kind} vs-glyph--${variant}`} aria-hidden="true">
      {kind === 'upload' && (
        <svg viewBox="0 0 64 64" fill="none">
          <path
            d="M22 39H17C11.5 39 7 34.8 7 29.5C7 24.7 10.6 20.8 15.3 20.1C17 13.7 22.8 9 29.8 9C38.1 9 44.8 15.6 45 23.8C49.6 24.5 53 28.4 53 33.1C53 36.4 51.3 39 48 39"
            stroke="#2589FF"
            strokeWidth="2.8"
            strokeLinecap="round"
          />
          <path d="M25 27L25 18M25 18L21 22M25 18L29 22" stroke="#00D9FF" strokeWidth="2.8" strokeLinecap="round" strokeLinejoin="round" />
          <rect x="25" y="27" width="24" height="30" rx="4" fill="rgba(37,137,255,0.18)" stroke="#00D9FF" strokeWidth="2.2" />
          <circle cx="37" cy="40" r="5" stroke="#00D9FF" strokeWidth="1.8" />
          <text x="37" y="34" textAnchor="middle" fill="#60A5FA" fontSize="5" fontWeight="800">PASSPORT</text>
        </svg>
      )}

      {kind === 'ocr' && (
        <svg viewBox="0 0 64 64" fill="none">
          <path d="M12 20V12H20M44 12H52V20M12 44V52H20M44 52H52V44" stroke="#00D9FF" strokeWidth="2.6" strokeLinecap="round" />
          <rect x="18" y="16" width="24" height="28" rx="3" fill="rgba(37,137,255,0.12)" stroke="#38BDF8" strokeWidth="2" />
          <path d="M23 23H37M23 29H37M23 35H31" stroke="#60A5FA" strokeWidth="2.2" strokeLinecap="round" />
          <rect x="30" y="36" width="22" height="12" rx="4" fill="#075BEE" stroke="#00D9FF" strokeWidth="1.6" />
          <text x="41" y="44.5" textAnchor="middle" fill="#FFFFFF" fontSize="7.5" fontWeight="800">OCR</text>
        </svg>
      )}

      {kind === 'validation' && (
        <svg viewBox="0 0 64 64" fill="none">
          <rect x="14" y="11" width="28" height="38" rx="4" fill="rgba(37,137,255,0.12)" stroke="#38BDF8" strokeWidth="2.2" />
          <path d="M21 21H35M21 28H35M21 35H29" stroke="#60A5FA" strokeWidth="2.4" strokeLinecap="round" />
          <circle cx="43" cy="41" r="11" fill="#16C95A" stroke="#86EFAC" strokeWidth="2" />
          <path d="M38 41L41.5 44.5L48.5 37.5" stroke="#FFFFFF" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )}

      {kind === 'tampering' && (
        <svg viewBox="0 0 64 64" fill="none">
          <circle cx="28" cy="27" r="14" fill="rgba(255,77,94,0.14)" stroke="#FF4D5E" strokeWidth="2.8" />
          <path d="M38 37L51 50" stroke="#FF4D5E" strokeWidth="4.2" strokeLinecap="round" />
          <path d="M23 28C23 24.5 25.5 22 28 22C30.5 22 33 24.5 33 28C33 31.5 30.5 34 28 34" stroke="#FF8A9B" strokeWidth="1.8" strokeLinecap="round" />
          <path d="M26 28.5C26 26.8 27 25.5 28 25.5C29 25.5 30 26.8 30 28.5C30 30.5 29 31.8 27.5 32.5" stroke="#FFB3BD" strokeWidth="1.6" strokeLinecap="round" />
        </svg>
      )}

      {kind === 'face' && (
        <svg viewBox="0 0 64 64" fill="none">
          <path d="M11 21V13H19M45 13H53V21M11 43V51H19M45 51H53V43" stroke="#00D9FF" strokeWidth="2.5" strokeLinecap="round" />
          <ellipse cx="32" cy="31" rx="12" ry="15" fill="rgba(0,217,255,0.12)" stroke="#38BDF8" strokeWidth="2" />
          <path d="M25 27H29M35 27H39M32 27V34M27 39C29.5 41 34.5 41 37 39" stroke="#00D9FF" strokeWidth="1.8" strokeLinecap="round" />
          <circle cx="27" cy="27" r="1.4" fill="#00D9FF" />
          <circle cx="37" cy="27" r="1.4" fill="#00D9FF" />
        </svg>
      )}

      {kind === 'risk' && (
        <svg viewBox="0 0 64 64" fill="none">
          <path d="M12 40A20 20 0 0 1 25 21" stroke="#22C985" strokeWidth="6" strokeLinecap="round" />
          <path d="M27 20.5A20 20 0 0 1 40 21.5" stroke="#FFB020" strokeWidth="6" />
          <path d="M42 22.5A20 20 0 0 1 52 40" stroke="#FF4D5E" strokeWidth="6" strokeLinecap="round" />
          <path d="M32 39L40 28" stroke="#FFFFFF" strokeWidth="2.5" strokeLinecap="round" />
          <circle cx="32" cy="39" r="3.2" fill="#2589FF" />
          <path d="M47 36L55 39.5V45C55 50 51.5 53.2 47 54.5C42.5 53.2 39 50 39 45V39.5L47 36Z" fill="#16C95A" stroke="#86EFAC" strokeWidth="1.5" />
          <path d="M44 45L46.2 47.2L50.2 43.2" stroke="#FFFFFF" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )}

      {kind === 'report' && (
        <svg viewBox="0 0 64 64" fill="none">
          <rect x="16" y="13" width="30" height="40" rx="4" fill="rgba(37,137,255,0.14)" stroke="#38BDF8" strokeWidth="2.2" />
          <rect x="25" y="9" width="12" height="7" rx="2" fill="#2589FF" />
          <path d="M22 25L25 28L29 23M22 34L25 37L29 32M22 43L25 46L29 41" stroke="#22C985" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M32 26H41M32 35H41M32 44H39" stroke="#60A5FA" strokeWidth="2.2" strokeLinecap="round" />
        </svg>
      )}

      {kind === 'history' && (
        <svg viewBox="0 0 64 64" fill="none">
          <ellipse cx="28" cy="18" rx="14" ry="5.5" fill="rgba(37,137,255,0.22)" stroke="#38BDF8" strokeWidth="2.2" />
          <path d="M14 18V30C14 33 20.3 35.5 28 35.5C30 35.5 32 35.3 33.8 35" stroke="#38BDF8" strokeWidth="2.2" />
          <path d="M14 30V42C14 45 20.3 47.5 28 47.5C30.5 47.5 32.8 47.2 34.8 46.7" stroke="#A855F7" strokeWidth="2.2" />
          <circle cx="43" cy="41" r="9" fill="rgba(168,85,247,0.2)" stroke="#A855F7" strokeWidth="2.4" />
          <path d="M49.5 47.5L55 53" stroke="#A855F7" strokeWidth="3.2" strokeLinecap="round" />
        </svg>
      )}

      {kind === 'analytics' && (
        <svg viewBox="0 0 64 64" fill="none">
          <rect x="12" y="38" width="8" height="14" rx="2" fill="#38BDF8" />
          <rect x="24" y="30" width="8" height="22" rx="2" fill="#2589FF" />
          <rect x="36" y="22" width="8" height="30" rx="2" fill="#6366F1" />
          <rect x="48" y="15" width="8" height="37" rx="2" fill="#A855F7" />
          <path d="M13 30L27 20L38 23L52 10" stroke="#00D9FF" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M46 10H52V16" stroke="#00D9FF" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )}
    </span>
  );
}
