import { useNavigate } from 'react-router-dom';
import { ArrowRight, Box, LayoutGrid } from 'lucide-react';
import PublicLayout from '../../common/layouts/PublicLayout';
import ModuleGlyph from '../../common/components/ModuleGlyph/ModuleGlyph';
import { useAuth } from '../../hooks/useAuth';
import { SYSTEM_MODULES } from './Modules.js';
import './Modules.css';

export default function Modules() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();

  const handleOpenModule = (route) => {
    navigate(isAuthenticated ? route : `/login?next=${encodeURIComponent(route)}`);
  };

  return (
    <PublicLayout>
      <section className="vs-pub-showcase vs-modules-page">
        <div className="vs-pub-showcase__bg" aria-hidden="true">
          <svg className="vs-pub-bg__globe" viewBox="0 0 260 260">
            <circle cx="80" cy="130" r="110" fill="none" stroke="var(--cyan)" strokeOpacity="0.28" strokeWidth="1.2" strokeDasharray="3 4" />
            <ellipse cx="80" cy="130" rx="110" ry="44" fill="none" stroke="var(--primary-blue)" strokeOpacity="0.32" strokeWidth="1" />
          </svg>

          <svg className="vs-pub-bg__tower" viewBox="0 0 220 180">
            <path d="M10 155H120V135H10V155Z" fill="var(--primary-blue)" fillOpacity="0.14" />
            <rect x="135" y="70" width="46" height="90" rx="4" fill="var(--primary-blue)" fillOpacity="0.18" />
            <rect x="128" y="45" width="60" height="26" rx="4" fill="var(--cyan)" fillOpacity="0.22" />
            <circle cx="195" cy="24" r="6" fill="var(--cyan)" fillOpacity="0.4" />
          </svg>

          <svg className="vs-pub-bg__wave" viewBox="0 0 1440 120" preserveAspectRatio="none">
            <path
              d="M0,70 C240,120 480,20 720,68 C960,115 1200,25 1440,66 L1440,120 L0,120 Z"
              fill="var(--primary-blue)"
              fillOpacity="0.12"
            />
          </svg>
        </div>

        <div className="container vs-pub-showcase__inner">
          <div className="vs-pub-showcase__header">
            <span className="vs-pub-pill">
              <LayoutGrid size={14} className="vs-modules__pill-dark" aria-hidden="true" />
              <Box size={14} className="vs-modules__pill-light" aria-hidden="true" />
              <span>System Modules</span>
            </span>

            <h1>
              Integrated{' '}
              <span className="vs-pub-accent">AI Screening Modules</span>
            </h1>
            <p>
              A unified suite of intelligent modules that work together to verify documents, detect fraud, and assess identity risk.
            </p>
          </div>

          <div className="vs-modules-grid">
            {SYSTEM_MODULES.map((mod) => (
              <button
                key={mod.code}
                type="button"
                className="vs-card vs-card--glow-blue vs-module-card"
                onClick={() => handleOpenModule(mod.route)}
              >
                <span className="vs-module-card__code">{mod.code}</span>

                <div className={`vs-module-card__icon vs-module-card__icon--${mod.tone}`}>
                  <ModuleGlyph kind={mod.kind} />
                </div>

                <div className="vs-module-card__body">
                  <h2>{mod.title}</h2>
                  <p>{mod.description}</p>
                </div>

                <span className="vs-module-card__arrow" aria-hidden="true">
                  <ArrowRight size={16} />
                </span>
              </button>
            ))}
          </div>
        </div>
      </section>
    </PublicLayout>
  );
}
