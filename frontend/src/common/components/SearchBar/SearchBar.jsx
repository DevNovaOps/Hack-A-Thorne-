import { Search } from 'lucide-react';
import './SearchBar.css';

export default function SearchBar({
  value,
  onChange,
  placeholder = 'Search cases, documents, or case ID...',
  shortcutHint,
  className = '',
  onKeyDown,
  inputRef,
}) {
  return (
    <div className={`vs-searchbar ${className}`}>
      <Search size={16} className="vs-searchbar__icon" aria-hidden="true" />
      <input
        ref={inputRef}
        type="search"
        value={value}
        onChange={(e) => onChange?.(e.target.value)}
        onKeyDown={onKeyDown}
        placeholder={placeholder}
        className="vs-searchbar__input"
        aria-label={placeholder}
      />
      {shortcutHint && <kbd className="vs-searchbar__kbd">{shortcutHint}</kbd>}
    </div>
  );
}
