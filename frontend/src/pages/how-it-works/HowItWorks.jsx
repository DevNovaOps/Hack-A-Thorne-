import { Fragment } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, ChevronRight, Settings } from 'lucide-react';
import PublicLayout from '../../common/layouts/PublicLayout';
import ModuleGlyph from '../../common/components/ModuleGlyph/ModuleGlyph';
import Button from '../../common/components/Button/Button';
import { useAuth } from '../../hooks/useAuth';
import { HOW_IT_WORKS_STEPS } from './HowItWorks.js';
import './HowItWorks.css';

export default function HowItWorks() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();

  const handleOpenStep = (route) => {
    navigate(isAuthenticated ? route : `/login?next=${encodeURIComponent(route)}`);
  };

  return (
    <PublicLayout>
      <section className="vs-pub-showcase vs-hiw-page">
        <div className="vs-pub-showcase__bg" aria-hidden="true">
          <svg className="vs-pub-bg__globe" viewBox="0 0 260 260">
            <circle cx="80" cy="130" r="110" fill="none" stroke="var(--cyan)" strokeOpacity="0.28" strokeWidth="1.2" strokeDasharray="3 4" />
            <ellipse cx="80" cy="130" rx="110" ry="44" fill="none" stroke="var(--primary-blue)" strokeOpacity="0.32" strokeWidth="1" />
          </svg>

          <svg className="vs-hiw__horizon" viewBox="0 0 1200 180" preserveAspectRatio="none">
            <ellipse cx="600" cy="240" rx="640" ry="200" fill="rgba(37,137,255,0.12)" stroke="var(--cyan)" strokeOpacity="0.45" strokeWidth="1.5" />
            <ellipse cx="600" cy="240" rx="520" ry="165" fill="none" stroke="var(--primary-blue)" strokeOpacity="0.32" strokeWidth="1" strokeDasharray="4 6" />
          </svg>
        </div>

        <div className="container vs-pub-showcase__inner">
          <div className="vs-pub-showcase__header">
            <span className="vs-pub-pill">
              <Settings size={14} aria-hidden="true" />
              <span>How It Works</span>
            </span>

            <h1>
              From Document Upload to{' '}
              <span className="vs-pub-accent">Officer Decision</span>
            </h1>
            <p>
              A simple, AI-powered workflow that verifies identity, detects forgery, and provides a clear risk assessment in seconds.
            </p>
          </div>

          <div className="vs-hiw__pipeline">
            {HOW_IT_WORKS_STEPS.map((item, idx) => (
              <Fragment key={item.step}>
                <button
                  type="button"
                  className="vs-card vs-card--glow-blue vs-hiw__step-card"
                  onClick={() => handleOpenStep(item.route)}
                >
                  <span className="vs-hiw__num">{item.step}</span>
                  <div className="vs-hiw__icon-wrap">
                    <ModuleGlyph kind={item.kind} />
                    {item.badgeText && (
                      <span className="vs-hiw__score-pill">{item.badgeText}</span>
                    )}
                  </div>
                  <h2>{item.title}</h2>
                  <p>{item.description}</p>
                </button>

                {idx < HOW_IT_WORKS_STEPS.length - 1 && (
                  <ChevronRight className="vs-hiw__chevron" size={18} aria-hidden="true" />
                )}
              </Fragment>
            ))}
          </div>

          <div className="vs-hiw__cta-wrap">
            <Button
              variant="primary"
              size="lg"
              onClick={() => handleOpenStep('/screening/new')}
            >
              <span>Try the 8-Step Screening Flow</span>
              <ArrowRight size={17} aria-hidden="true" />
            </Button>
          </div>
        </div>
      </section>
    </PublicLayout>
  );
}
