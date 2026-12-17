import { Link } from 'react-router-dom';
import { ArrowLeft, ShieldCheck } from 'lucide-react';
import BrandLogo from '../components/BrandLogo/BrandLogo';
import ThemeToggle from '../components/ThemeToggle/ThemeToggle';
import ModuleGlyph from '../components/ModuleGlyph/ModuleGlyph';
import './AuthLayout.css';

const AUTH_HIGHLIGHTS = [
  { kind: 'ocr', title: 'Real-Time OCR & MRZ', text: 'Extract & validate travel documents in seconds.' },
  { kind: 'tampering', title: 'Forensic Tampering Scan', text: 'Pixel ELA, font & stamp manipulation checks.' },
  { kind: 'face', title: 'Biometric Face Match', text: '68-point facial landmark & liveness check.' },
];

export default function AuthLayout({ children, heading, subheading }) {
  return (
    <div className="vs-auth-layout">
      <div className="vs-auth-layout__bg" aria-hidden="true">
        <div className="vs-auth-layout__overlay" />
        <svg className="vs-auth-layout__globe" viewBox="0 0 280 280">
          <circle cx="90" cy="140" r="118" fill="none" stroke="var(--cyan)" strokeOpacity="0.3" strokeWidth="1.2" strokeDasharray="3 4" />
          <ellipse cx="90" cy="140" rx="118" ry="46" fill="none" stroke="var(--primary-blue)" strokeOpacity="0.34" strokeWidth="1" />
          <ellipse cx="90" cy="140" rx="48" ry="118" fill="none" stroke="var(--orange)" strokeOpacity="0.28" strokeWidth="1" />
          <circle cx="152" cy="96" r="3.5" fill="var(--orange)" />
          <circle cx="176" cy="166" r="3" fill="var(--cyan)" />
        </svg>

        <svg className="vs-auth-layout__wave" viewBox="0 0 1440 120" preserveAspectRatio="none">
          <path
            d="M0,74 C240,120 480,22 720,70 C960,115 1200,26 1440,68 L1440,120 L0,120 Z"
            fill="var(--primary-blue)"
            fillOpacity="0.13"
          />
          <path
            d="M0,90 C280,42 540,112 860,64 C1120,28 1300,90 1440,74"
            fill="none"
            stroke="var(--cyan)"
            strokeOpacity="0.42"
            strokeWidth="1.5"
            strokeDasharray="4 6"
          />
        </svg>
      </div>

      <header className="vs-auth-layout__header">
        <div className="container vs-auth-layout__header-inner">
          <BrandLogo to="/" />
          <div className="vs-auth-layout__header-actions">
            <Link to="/" className="vs-auth-layout__home-link">
              <ArrowLeft size={15} aria-hidden="true" />
              <span>Back to Home</span>
            </Link>
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="container vs-auth-layout__main">
        <section className="vs-auth-layout__info">
          <span className="vs-auth-layout__pill">
            <ShieldCheck size={15} aria-hidden="true" />
            <span>AI-Powered Border Security</span>
          </span>

          <h1>
            AI-Based Fake <br />
            <span className="gradient-accent-text">Identity &amp; Document</span> <br />
            Screening Portal
          </h1>

          <p className="vs-auth-layout__lead">
            Authenticate as an immigration or compliance officer to screen identity documents, review forensic heatmaps, and record verified risk decisions.
          </p>

          <div className="vs-auth-layout__highlights">
            {AUTH_HIGHLIGHTS.map((item) => (
              <div key={item.kind} className="vs-card vs-card--glow-blue vs-auth-highlight">
                <ModuleGlyph kind={item.kind} />
                <div>
                  <strong>{item.title}</strong>
                  <span>{item.text}</span>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className="vs-auth-layout__card-col">
          <div className="vs-auth-layout__card vs-card vs-card--glow-blue">
            <div className="vs-auth-layout__card-head">
              <h2>{heading}</h2>
              {subheading && <p>{subheading}</p>}
            </div>
            {children}
          </div>
        </section>
      </main>
    </div>
  );
}
