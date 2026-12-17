import './StatCard.css';

export default function StatCard({ label, value, trend, tone = 'blue', icon: Icon }) {
  const glowMap = {
    blue: 'vs-card--glow-blue',
    green: 'vs-card--glow-green',
    amber: 'vs-card--glow-amber',
    danger: 'vs-card--glow-danger',
    purple: 'vs-card--glow-purple',
  };

  return (
    <div className={`vs-card vs-stat-card ${glowMap[tone] || ''}`}>
      <div className={`vs-stat-card__icon vs-stat-card__icon--${tone}`}>
        {Icon && <Icon size={20} aria-hidden="true" />}
      </div>
      <div className="vs-stat-card__content">
        <div className="vs-stat-card__label">{label}</div>
        <div className="vs-stat-card__value">{value}</div>
        {trend && <div className={`vs-stat-card__trend vs-stat-card__trend--${tone}`}>{trend}</div>}
      </div>
    </div>
  );
}
