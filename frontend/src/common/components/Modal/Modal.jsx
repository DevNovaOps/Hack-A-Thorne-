import { useEffect, useId, useRef } from 'react';
import { X } from 'lucide-react';
import './Modal.css';

export default function Modal({ isOpen, onClose, title, subtitle, children, maxWidth = '640px' }) {
  const dialogRef = useRef(null);
  const titleId = useId();
  const pressedOutsideRef = useRef(false);

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;
    if (isOpen && !dialog.open) {
      dialog.showModal();
    } else if (!isOpen && dialog.open) {
      dialog.close();
    }
  }, [isOpen]);

  const isOutside = (e, dialog) => {
    const r = dialog.getBoundingClientRect();
    return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
  };

  return (
    <dialog
      ref={dialogRef}
      className="vs-modal"
      style={{ maxWidth: `min(92vw, ${maxWidth})` }}
      aria-labelledby={titleId}
      closedby="any"
      onClose={() => onClose?.()}
      onPointerDown={(e) => {
        if (dialogRef.current) pressedOutsideRef.current = isOutside(e, dialogRef.current);
      }}
      onPointerUp={(e) => {
        if (pressedOutsideRef.current && dialogRef.current && isOutside(e, dialogRef.current)) {
          onClose?.();
        }
        pressedOutsideRef.current = false;
      }}
    >
      <div className="vs-modal__header">
        <div>
          <h1 id={titleId} className="vs-modal__title">
            {title}
          </h1>
          {subtitle && <p className="vs-modal__subtitle">{subtitle}</p>}
        </div>
        <button
          type="button"
          className="vs-modal__close"
          onClick={() => onClose?.()}
          aria-label="Close dialog"
        >
          <X size={17} aria-hidden="true" />
        </button>
      </div>
      <div className="vs-modal__body">{children}</div>
    </dialog>
  );
}
