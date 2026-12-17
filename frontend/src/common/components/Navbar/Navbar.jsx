import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { ChevronDown, Lock, Menu, X } from 'lucide-react';
import BrandLogo from '../BrandLogo/BrandLogo';
import ThemeToggle from '../ThemeToggle/ThemeToggle';
import { PUBLIC_NAV_LINKS } from '../../scripts/navigation';
import { useAuth } from '../../../hooks/useAuth';
import './Navbar.css';

export default function Navbar() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [modulesOpen, setModulesOpen] = useState(false);
  const navRef = useRef(null);

  useEffect(() => {
    const onOutside = (e) => {
      if (navRef.current && !navRef.current.contains(e.target)) {
        setModulesOpen(false);
      }
    };
    const onEsc = (e) => {
      if (e.key === 'Escape') {
        setModulesOpen(false);
        setMobileOpen(false);
      }
    };
    document.addEventListener('pointerdown', onOutside);
    document.addEventListener('keydown', onEsc);
    return () => {
      document.removeEventListener('pointerdown', onOutside);
      document.removeEventListener('keydown', onEsc);
    };
  }, []);

  const handleChildClick = (child) => {
    setModulesOpen(false);
    setMobileOpen(false);
    if (child.isPublic || isAuthenticated) {
      navigate(child.path);
    } else {
      navigate(`/login?next=${encodeURIComponent(child.path)}`);
    }
  };

  return (
    <header ref={navRef} className="vs-navbar">
      <div className="container vs-navbar__inner">
        <BrandLogo to="/" />

        <nav className="vs-navbar__nav" aria-label="Primary">
          <ul className="vs-navbar__list">
            {PUBLIC_NAV_LINKS.map((item) => {
              if (item.children) {
                const active = pathname === item.path;
                return (
                  <li
                    key={item.label}
                    className="vs-navbar__dropdown-wrap"
                    onMouseEnter={() => setModulesOpen(true)}
                    onMouseLeave={() => setModulesOpen(false)}
                  >
                    <button
                      type="button"
                      className={`vs-navbar__link vs-navbar__trigger ${active ? 'is-active' : ''}`}
                      aria-expanded={modulesOpen}
                      onClick={() => {
                        if (active) {
                          setModulesOpen((p) => !p);
                        } else {
                          setModulesOpen(false);
                          navigate(item.path);
                        }
                      }}
                    >
                      <span>{item.label}</span>
                      <ChevronDown size={14} aria-hidden="true" />
                    </button>

                    {modulesOpen && (
                      <div className="vs-navbar__dropdown vs-glass">
                        {item.children.map((child) => (
                          <button
                            key={child.label}
                            type="button"
                            className="vs-navbar__dropdown-item"
                            onClick={() => handleChildClick(child)}
                          >
                            {child.label}
                          </button>
                        ))}
                      </div>
                    )}
                  </li>
                );
              }

              if (item.href) {
                return (
                  <li key={item.label}>
                    <a href={item.href} className="vs-navbar__link">
                      {item.label}
                    </a>
                  </li>
                );
              }

              const active = pathname === item.path;
              return (
                <li key={item.label}>
                  <Link
                    to={item.path}
                    className={`vs-navbar__link ${active ? 'is-active' : ''}`}
                    aria-current={active ? 'page' : undefined}
                  >
                    {item.label}
                  </Link>
                </li>
              );
            })}
          </ul>
        </nav>

        <div className="vs-navbar__actions">
          <ThemeToggle />

          <Link
            to={isAuthenticated ? '/dashboard' : '/login'}
            className="vs-navbar__secure-btn"
          >
            <Lock size={15} aria-hidden="true" />
            <span>{isAuthenticated ? 'Officer Workspace' : 'Secure Access'}</span>
          </Link>

          <button
            type="button"
            className="vs-navbar__hamburger"
            onClick={() => setMobileOpen((prev) => !prev)}
            aria-expanded={mobileOpen}
            aria-label={mobileOpen ? 'Close menu' : 'Open menu'}
          >
            {mobileOpen ? <X size={19} aria-hidden="true" /> : <Menu size={19} aria-hidden="true" />}
          </button>
        </div>
      </div>

      {mobileOpen && (
        <div className="vs-navbar__drawer vs-glass">
          <nav aria-label="Mobile Navigation" className="vs-navbar__drawer-nav">
            {PUBLIC_NAV_LINKS.map((item) =>
              item.href ? (
                <a
                  key={item.label}
                  href={item.href}
                  className="vs-navbar__drawer-link"
                  onClick={() => setMobileOpen(false)}
                >
                  {item.label}
                </a>
              ) : (
                <Link
                  key={item.label}
                  to={item.path}
                  className={`vs-navbar__drawer-link ${pathname === item.path ? 'is-active' : ''}`}
                  onClick={() => setMobileOpen(false)}
                >
                  {item.label}
                </Link>
              )
            )}
            <Link
              to={isAuthenticated ? '/dashboard' : '/login'}
              className="vs-navbar__secure-btn vs-navbar__drawer-btn"
              onClick={() => setMobileOpen(false)}
            >
              <Lock size={15} aria-hidden="true" />
              <span>{isAuthenticated ? 'Officer Workspace' : 'Secure Access'}</span>
            </Link>
          </nav>
        </div>
      )}
    </header>
  );
}
