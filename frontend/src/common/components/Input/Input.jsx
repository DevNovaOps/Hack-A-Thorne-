import { useId } from 'react';
import './Input.css';

export default function Input({
  label,
  error,
  hint,
  className = '',
  id,
  ...rest
}) {
  const autoId = useId();
  const inputId = id || autoId;

  return (
    <div className={`vs-field ${className}`}>
      {label && (
        <label htmlFor={inputId} className="vs-field__label">
          {label}
        </label>
      )}
      <input
        id={inputId}
        className={`vs-field__input ${error ? 'is-error' : ''}`}
        aria-invalid={Boolean(error)}
        {...rest}
      />
      {error && <span className="vs-field__error">{error}</span>}
      {!error && hint && <span className="vs-field__hint">{hint}</span>}
    </div>
  );
}
