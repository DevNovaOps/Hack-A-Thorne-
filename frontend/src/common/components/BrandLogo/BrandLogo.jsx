import { Link } from 'react-router-dom';
import './BrandLogo.css';

export default function BrandLogo({ to = '/', size = 'md' }) {
  return (
    <Link to={to} className={`vs-brand vs-brand--${size}`}>
      <img
        src="/assets/icons/verishield-logo.svg"
        alt=""
        className="vs-brand__icon"
        aria-hidden="true"
      />
      <span className="vs-brand__text">
        <span className="vs-brand__main">VeriShield</span>{' '}
        <span className="vs-brand__accent">AI</span>
      </span>
    </Link>
  );
}
