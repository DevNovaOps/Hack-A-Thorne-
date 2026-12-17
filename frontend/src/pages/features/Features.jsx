import { useNavigate } from 'react-router-dom';
import { ArrowRight, Star } from 'lucide-react';
import PublicLayout from '../../common/layouts/PublicLayout';
import ModuleGlyph from '../../common/components/ModuleGlyph/ModuleGlyph';
import { useAuth } from '../../hooks/useAuth';
import { PLATFORM_FEATURES } from './Features.js';
import './Features.css';

export default function Features() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();

  const handleOpenFeature = (route) => {
    navigate(isAuthenticated ? route : `/login?next=${encodeURIComponent(route)}`);
  };

  return (
    <PublicLayout>
      <section className="vs-pub-showcase vs-features-page">
        {/* Ambient Cyber Globe Left, Checkpoint Tower Right, Mesh Wave Bottom */}
        <div className="vs-pub-showcase__bg" aria-hidden="true">
          <svg className="vs-pub-bg__globe" viewBox="0 0 260 260">
            <circle cx="80" cy="130" r="110" fill="none" stroke="var(--cyan)" strokeOpacity="0.28" strokeWidth="1.2" strokeDasharray="3 4" />
            <ellipse cx="80" cy="130" rx="110" ry="44" fill="none" stroke="var(--primary-blue)" strokeOpacity="0.32" strokeWidth="1" />
            <ellipse cx="80" cy="130" rx="46" ry="110" fill="none" stroke="var(--primary-blue)" strokeOpacity="0.3" strokeWidth="1" />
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
            <path
              d="M0,88 C280,40 540,110 860,64 C1120,28 1300,90 1440,74"
              fill="none"
              stroke="var(--cyan)"
              strokeOpacity="0.4"
              strokeWidth="1.5"
              strokeDasharray="4 6"
            />
          </svg>
        </div>

        <div className="container vs-pub-showcase__inner">
          <div className="vs-pub-showcase__header">
            <span className="vs-pub-pill">
              <Star size={14} aria-hidden="true" />
              <span>Features</span>
            </span>

            <h1>
              Powerful AI Capabilities for{' '}
              <span className="vs-pub-accent">Border Security</span>
            </h1>
            <p>
              A comprehensive suite of AI-driven tools to verify documents, detect fraud, and assess identity risk in real time.
            </p>
          </div>

          <div className="vs-features-grid">
            {PLATFORM_FEATURES.map((feat) => (
              <button
                key={feat.id}
                type="button"
                className="vs-card vs-card--glow-blue vs-feature-tile"
                onClick={() => handleOpenFeature(feat.route)}
              >
                <ModuleGlyph kind={feat.kind} />
                <div className="vs-feature-tile__body">
                  <h2>{feat.title}</h2>
                  <p>{feat.description}</p>
                </div>
                <span className="vs-feature-tile__go" aria-hidden="true">
                  <ArrowRight size={15} />
                </span>
              </button>
            ))}
          </div>
        </div>
      </section>
    </PublicLayout>
  );
}
