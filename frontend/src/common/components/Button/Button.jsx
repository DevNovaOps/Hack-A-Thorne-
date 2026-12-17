import './Button.css';

export default function Button({
  variant = 'primary',
  size = 'md',
  type = 'button',
  className = '',
  children,
  ...rest
}) {
  return (
    <button
      type={type}
      className={`vs-btn vs-btn--${variant} vs-btn--${size} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}
