import { Moon, Sun } from 'lucide-react';
import { useTheme } from '../../../hooks/useTheme';
import './ThemeToggle.css';

export default function ThemeToggle({ className = '' }) {
  const { isDark, setTheme } = useTheme();

  return (
    <div className={`vs-theme-pill ${className}`} role="group" aria-label="Theme selector">
      <button
        type="button"
        className={`vs-theme-pill__btn ${!isDark ? 'is-active' : ''}`}
        onClick={() => setTheme('light')}
        aria-label="Light theme"
        aria-pressed={!isDark}
        title="Light theme"
      >
        <Sun size={15} aria-hidden="true" />
      </button>
      <span className="vs-theme-pill__sep" aria-hidden="true" />
      <button
        type="button"
        className={`vs-theme-pill__btn ${isDark ? 'is-active' : ''}`}
        onClick={() => setTheme('dark')}
        aria-label="Dark theme"
        aria-pressed={isDark}
        title="Dark theme"
      >
        <Moon size={15} aria-hidden="true" />
      </button>
    </div>
  );
}
