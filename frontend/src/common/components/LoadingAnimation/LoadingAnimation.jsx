import './LoadingAnimation.css';

export default function LoadingAnimation({ label = 'Analyzing document...' }) {
  return (
    <div className="vs-loader" role="status" aria-live="polite">
      <span className="vs-loader__ring" aria-hidden="true" />
      <span className="vs-loader__text">{label}</span>
    </div>
  );
}
