import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';
import { useScreening } from '../../../hooks/useScreening';
import './Notification.css';

const ICON_MAP = {
  success: CheckCircle2,
  error: AlertCircle,
  info: Info,
};

export default function Notification() {
  const { toasts, dismissToast } = useScreening();

  if (toasts.length === 0) return null;

  return (
    <div className="vs-toasts" role="region" aria-label="Notifications" aria-live="polite">
      {toasts.map((toast) => {
        const Icon = ICON_MAP[toast.type] || Info;
        return (
          <div key={toast.id} className={`vs-toast vs-toast--${toast.type}`}>
            <Icon size={18} className="vs-toast__icon" aria-hidden="true" />
            <div className="vs-toast__content">
              {toast.title && <div className="vs-toast__title">{toast.title}</div>}
              {toast.message && <div className="vs-toast__message">{toast.message}</div>}
            </div>
            <button
              type="button"
              className="vs-toast__close"
              onClick={() => dismissToast(toast.id)}
              aria-label="Dismiss notification"
            >
              <X size={15} aria-hidden="true" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
