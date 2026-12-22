import './StatCard.css';

export default function StatCard({ label, value, trend, tone = 'blue', icon: Icon }) {
  return (
    <div className={`vs-card vs-stat-card vs-stat-card--${tone}`}>
      <div className="vs-stat-card__top">
        <span className="vs-stat-card__label">{label}</span>
        {Icon && (
          <span className={`vs-stat-card__icon vs-stat-card__icon--${tone}`}>
            <Icon size={17} aria-hidden="true" />
          </span>
        )}
      </div>

      <div className="vs-stat-card__value">{value}</div>

      {trend && (
        <div className={`vs-stat-card__trend vs-stat-card__trend--${tone}`}>
          <span className="vs-stat-card__dot" aria-hidden="true" />
          <span>{trend}</span>
        </div>
      )}
    </div>
  );
}
