import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import {
  ArrowRight,
  ClipboardCheck,
  FileText,
  Layers,
  Pause,
  Play,
  PlayCircle,
  ScanLine,
  ScanText,
  SearchCheck,
  Shield,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';
import PublicLayout from '../../common/layouts/PublicLayout';
import { useAuth } from '../../hooks/useAuth';
import {
  LANDING_FEATURES,
  LANDING_PLATFORM_MODULES,
  LANDING_WORKFLOW_STEPS,
} from './LandingPage.js';
import './LandingPage.css';

const FEATURE_ICONS = {
  ScanText,
  ClipboardCheck,
  SearchCheck,
  UserCheck,
};

export default function LandingPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { isAuthenticated } = useAuth();
  const videoRef = useRef(null);
  const [videoPaused, setVideoPaused] = useState(false);

  useEffect(() => {
    if (location.hash) {
      const target = document.getElementById(location.hash.slice(1));
      if (target) {
        target.scrollIntoView({ behavior: 'smooth', block: 'start' });
      }
    }
  }, [location.hash]);

  const videoSrc = '/assets/videos/homepage-background.mp4';
  const posterSrc = '/assets/images/homepage-video-poster.jpg';

  const handleToggleVideo = () => {
    const el = videoRef.current;
    if (!el) return;
    if (el.paused) {
      el.play().catch(() => {});
      setVideoPaused(false);
    } else {
      el.pause();
      setVideoPaused(true);
    }
  };

  const handleStartScreening = () => {
    if (isAuthenticated) {
      navigate('/screening/new');
    } else {
      navigate('/login?next=/screening/new');
    }
  };

  return (
    <PublicLayout>
      <div className="vs-landing">
        {/* HERO WITH MANDATORY HTML5 VIDEO BACKGROUND */}
        <section id="hero" className="vs-landing__hero">
          <video
            ref={videoRef}
            className="hero-video"
            autoPlay
            muted
            loop
            playsInline
            preload="auto"
            poster={posterSrc}
          >
            <source src={videoSrc} type="video/mp4" />
          </video>

          <div className="hero-overlay" aria-hidden="true" />

          <div className="container vs-landing__hero-grid">
            {/* Left Copy */}
            <div className="vs-landing__copy">
              <div className="vs-landing__badge">
                <Shield size={15} aria-hidden="true" />
                <span>AI-Powered Border Security</span>
              </div>

              <h1 className="vs-landing__headline">
                AI-Based Fake
                <br />
                <span className="gradient-accent-text">Identity &amp; Document</span>
                <br />
                Screening System
              </h1>

              <p className="vs-landing__desc">
                Screen identity documents, detect signs of tampering, and review risk with AI-assisted evidence.
              </p>

              <div className="vs-landing__cta-row">
                <button
                  type="button"
                  className="vs-landing__cta-primary"
                  onClick={handleStartScreening}
                >
                  <ScanLine size={18} aria-hidden="true" />
                  <span>Start Screening</span>
                </button>

                <Link to="/how-it-works" className="vs-landing__cta-secondary">
                  <PlayCircle size={18} aria-hidden="true" />
                  <span>See How It Works</span>
                </Link>
              </div>
            </div>

            {/* Right open stage showcasing the live animated 1080p checkpoint video */}
            <div className="vs-landing__stage">
              <button
                type="button"
                className="vs-landing__video-toggle"
                onClick={handleToggleVideo}
                aria-label={videoPaused ? 'Play background video' : 'Pause background video'}
                title={videoPaused ? 'Play background video' : 'Pause background video'}
              >
                {videoPaused ? <Play size={15} aria-hidden="true" /> : <Pause size={15} aria-hidden="true" />}
              </button>
            </div>
          </div>

          {/* 4 Feature Cards Row */}
          <div className="container vs-landing__features-strip">
            {LANDING_FEATURES.map((feat) => {
              const Icon = FEATURE_ICONS[feat.icon] || ScanText;
              return (
                <article
                  key={feat.id}
                  className={`vs-hero-feature vs-hero-feature--${feat.tone} vs-glass`}
                >
                  <span className={`vs-hero-feature__icon vs-hero-feature__icon--${feat.tone}`}>
                    <Icon size={24} aria-hidden="true" />
                  </span>
                  <div>
                    <h2>{feat.title}</h2>
                    <p>{feat.description}</p>
                  </div>
                </article>
              );
            })}
          </div>

          {/* Bottom Evidence Strip */}
          <div className="container vs-landing__bottom-bar">
            <div className="vs-landing__pillars vs-glass">
              <span>
                <FileText size={15} aria-hidden="true" />
                Evidence-based analysis
              </span>
              <span className="sep" aria-hidden="true">|</span>
              <span>
                <ShieldCheck size={15} aria-hidden="true" />
                Officer review
              </span>
              <span className="sep" aria-hidden="true">|</span>
              <span>
                <Layers size={15} aria-hidden="true" />
                Document screening
              </span>
            </div>
          </div>
        </section>

        {/* FEATURES SECTION */}
        <section id="features" className="vs-landing__section">
          <div className="container">
            <div className="vs-landing__section-head">
              <span className="vs-landing__kicker">Core Capabilities</span>
              <h2>Real-Time Processing • High Accuracy • Stronger Border Security</h2>
              <p>
                Every uploaded document flows through automated extraction, ICAO format verification, pixel tampering forensics, and biometric face matching before officer sign-off.
              </p>
            </div>

            <div className="vs-landing__stats-row">
              <div className="vs-card vs-landing__stat-box">
                <strong>&lt; 2.4s</strong>
                <span>Real-time Processing</span>
              </div>
              <div className="vs-card vs-landing__stat-box">
                <strong>99.3%</strong>
                <span>Demo Benchmark Accuracy</span>
              </div>
              <div className="vs-card vs-landing__stat-box">
                <strong>5-Layer</strong>
                <span>Forensic &amp; Biometric Checks</span>
              </div>
            </div>
          </div>
        </section>

        {/* HOW IT WORKS */}
        <section id="how-it-works" className="vs-landing__section vs-landing__section--alt">
          <div className="container">
            <div className="vs-landing__section-head">
              <span className="vs-landing__kicker">Screening Pipeline</span>
              <h2>How VeriShield AI Screens Every Document</h2>
            </div>

            <div className="vs-landing__steps-grid">
              {LANDING_WORKFLOW_STEPS.map((item) => (
                <div key={item.step} className="vs-card vs-landing__step-card">
                  <span className="vs-landing__step-num">{item.step}</span>
                  <h3>{item.title}</h3>
                  <p>{item.detail}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* MODULES */}
        <section id="modules" className="vs-landing__section">
          <div className="container">
            <div className="vs-landing__section-head">
              <span className="vs-landing__kicker">Platform Modules</span>
              <h2>Built for Immigration &amp; Identity Screening Teams</h2>
            </div>

            <div className="vs-landing__modules-grid">
              {LANDING_PLATFORM_MODULES.map((mod) => (
                <button
                  key={mod.title}
                  type="button"
                  className="vs-card vs-landing__module-card"
                  onClick={() => navigate(isAuthenticated ? mod.route : `/login?next=${encodeURIComponent(mod.route)}`)}
                >
                  <div>
                    <h3>{mod.title}</h3>
                    <p>{mod.desc}</p>
                  </div>
                  <ArrowRight size={17} aria-hidden="true" />
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* ABOUT */}
        <section id="about" className="vs-landing__section vs-landing__section--alt">
          <div className="container vs-landing__about-box vs-card">
            <div>
              <span className="vs-landing__kicker">About PS8 — VeriShield AI</span>
              <h2>Transparent Evidence-Assisted Decisions</h2>
              <p>
                VeriShield AI pairs automated OCR, metadata forensics, and facial similarity scoring with mandatory human officer review. Demo values in demo mode are clearly labeled to separate simulated scoring from production AI endpoints.
              </p>
            </div>
            <button
              type="button"
              className="vs-landing__cta-primary"
              onClick={handleStartScreening}
            >
              <span>Launch Officer Screening</span>
              <ArrowRight size={17} aria-hidden="true" />
            </button>
          </div>
        </section>
      </div>
    </PublicLayout>
  );
}
