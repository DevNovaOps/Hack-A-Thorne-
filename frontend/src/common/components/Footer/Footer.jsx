import { Link } from 'react-router-dom';
import BrandLogo from '../BrandLogo/BrandLogo';
import './Footer.css';

export default function Footer() {
  return (
    <footer className="vs-footer">
      <div className="container vs-footer__grid">
        <div className="vs-footer__brand">
          <BrandLogo />
          <p className="vs-footer__desc">
            AI-Based Fake Identity &amp; Document Screening System delivering real-time OCR extraction, document validation, forensic tampering analysis, and biometric face verification.
          </p>
        </div>

        <div>
          <h3 className="vs-footer__heading">Platform</h3>
          <ul className="vs-footer__links">
            <li><Link to="/#features">Screening Capabilities</Link></li>
            <li><Link to="/#how-it-works">Workflow Pipeline</Link></li>
            <li><Link to="/#modules">Intelligence Modules</Link></li>
            <li><Link to="/#about">Security Architecture</Link></li>
          </ul>
        </div>

        <div>
          <h3 className="vs-footer__heading">Officer Workspace</h3>
          <ul className="vs-footer__links">
            <li><Link to="/dashboard">Officer Dashboard</Link></li>
            <li><Link to="/screening/new">New Screening</Link></li>
            <li><Link to="/history">Screening History</Link></li>
            <li><Link to="/analytics">Reports &amp; Analytics</Link></li>
          </ul>
        </div>

        <div>
          <h3 className="vs-footer__heading">Access</h3>
          <ul className="vs-footer__links">
            <li><Link to="/login">Officer Sign In</Link></li>
            <li><Link to="/forgot-password">Forgot Password</Link></li>
            <li><Link to="/profile">Officer Profile</Link></li>
          </ul>
        </div>
      </div>

      <div className="container vs-footer__bottom">
        <span>© 2026 PS8 — VeriShield AI Border Security Platform.</span>
        <span className="vs-footer__tag">Authorized Personnel Only • Demo Environment</span>
      </div>
    </footer>
  );
}
