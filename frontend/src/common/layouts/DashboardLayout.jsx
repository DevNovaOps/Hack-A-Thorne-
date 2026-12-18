import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Bell,
  ChevronDown,
  Home,
  Menu,
  ShieldAlert,
  User,
} from 'lucide-react';
import Sidebar from '../components/Sidebar/Sidebar';
import SearchBar from '../components/SearchBar/SearchBar';
import ThemeToggle from '../components/ThemeToggle/ThemeToggle';
import Modal from '../components/Modal/Modal';
import RiskBadge from '../components/RiskBadge/RiskBadge';
import { useAuth } from '../../hooks/useAuth';
import { useScreening } from '../../hooks/useScreening';
import { WATCHLIST_ENTRIES } from '../../data/mockDocuments';
import './DashboardLayout.css';

export default function DashboardLayout({
  title,
  accentTitle,
  subtitle,
  breadcrumbs = [],
  headerActions,
  bannerIcon: BannerIcon,
  children,
}) {
  const navigate = useNavigate();
  const { user, logout } = useAuth();
  const { cases, notifications, markNotificationsRead } = useScreening();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState('');
  const [notifOpen, setNotifOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [watchlistOpen, setWatchlistOpen] = useState(false);

  const searchInputRef = useRef(null);
  const searchWrapRef = useRef(null);
  const notifWrapRef = useRef(null);
  const profileWrapRef = useRef(null);

  useEffect(() => {
    const onKeyDown = (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        searchInputRef.current?.focus();
      } else if (e.key === 'Escape') {
        setNotifOpen(false);
        setProfileOpen(false);
        setSearchTerm('');
      }
    };

    const onPointerDown = (e) => {
      if (searchWrapRef.current && !searchWrapRef.current.contains(e.target)) {
        setSearchTerm('');
      }
      if (notifWrapRef.current && !notifWrapRef.current.contains(e.target)) {
        setNotifOpen(false);
      }
      if (profileWrapRef.current && !profileWrapRef.current.contains(e.target)) {
        setProfileOpen(false);
      }
    };

    document.addEventListener('keydown', onKeyDown);
    document.addEventListener('pointerdown', onPointerDown);
    return () => {
      document.removeEventListener('keydown', onKeyDown);
      document.removeEventListener('pointerdown', onPointerDown);
    };
  }, []);

  const unreadCount = notifications.filter((n) => n.unread).length;

  const matchingCases = searchTerm.trim()
    ? cases.filter(
        (c) =>
          c.id.toLowerCase().includes(searchTerm.toLowerCase()) ||
          c.subjectName.toLowerCase().includes(searchTerm.toLowerCase()) ||
          c.documentNumber.toLowerCase().includes(searchTerm.toLowerCase())
      )
    : [];

  return (
    <div className={`vs-dash-shell ${collapsed ? 'is-collapsed' : ''}`}>
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((p) => !p)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        onOpenWatchlist={() => setWatchlistOpen(true)}
      />

      <div className="vs-dash-shell__main">
        {/* Topbar */}
        <header className="vs-topbar">
          <div className="vs-topbar__left">
            <button
              type="button"
              className="vs-topbar__menu-btn"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation sidebar"
            >
              <Menu size={19} aria-hidden="true" />
            </button>

            <nav className="vs-breadcrumbs" aria-label="Breadcrumb">
              <Link to="/dashboard" className="vs-breadcrumbs__home" aria-label="Dashboard Home">
                <Home size={15} aria-hidden="true" />
              </Link>
              {breadcrumbs.map((crumb, idx) => (
                <span key={crumb.label} className="vs-breadcrumbs__segment">
                  <span aria-hidden="true">/</span>
                  {crumb.path && idx < breadcrumbs.length - 1 ? (
                    <Link to={crumb.path}>{crumb.label}</Link>
                  ) : (
                    <span className="vs-breadcrumbs__current">{crumb.label}</span>
                  )}
                </span>
              ))}
            </nav>
          </div>

          <div className="vs-topbar__right">
            <div ref={searchWrapRef} className="vs-topbar__search-wrap">
              <SearchBar
                inputRef={searchInputRef}
                value={searchTerm}
                onChange={setSearchTerm}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && matchingCases.length > 0) {
                    const first = matchingCases[0];
                    setSearchTerm('');
                    navigate(`/cases/${first.id}`);
                  }
                }}
                placeholder="Search cases or document ID..."
                shortcutHint="⌘K"
              />
              {matchingCases.length > 0 && (
                <div className="vs-topbar__search-results vs-glass">
                  {matchingCases.slice(0, 5).map((item) => (
                    <button
                      key={item.id}
                      type="button"
                      className="vs-topbar__search-item"
                      onClick={() => {
                        setSearchTerm('');
                        navigate(`/cases/${item.id}`);
                      }}
                    >
                      <span>
                        <strong>{item.id}</strong> — {item.subjectName}
                      </span>
                      <RiskBadge level={item.riskLevel} />
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div ref={notifWrapRef} className="vs-topbar__notif-wrap">
              <button
                type="button"
                className="vs-topbar__icon-btn"
                onClick={() => {
                  setNotifOpen((p) => !p);
                  setProfileOpen(false);
                  markNotificationsRead();
                }}
                aria-label="Notifications"
              >
                <Bell size={17} aria-hidden="true" />
                {unreadCount > 0 && <span className="vs-topbar__dot" aria-hidden="true" />}
              </button>

              {notifOpen && (
                <div className="vs-topbar__popover vs-glass">
                  <div className="vs-topbar__popover-head">
                    <strong>Security Alerts</strong>
                    <span>{notifications.length} total</span>
                  </div>
                  <ul className="vs-topbar__notif-list">
                    {notifications.map((n) => (
                      <li key={n.id} className="vs-topbar__notif-item">
                        <strong>{n.title}</strong>
                        <p>{n.detail}</p>
                        <span>{n.time}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            <ThemeToggle />

            <div ref={profileWrapRef} className="vs-topbar__profile-wrap">
              <button
                type="button"
                className="vs-topbar__profile-btn"
                onClick={() => {
                  setProfileOpen((p) => !p);
                  setNotifOpen(false);
                }}
              >
                <img
                  src={user?.avatarUrl || '/assets/images/officer-tan.jpg'}
                  alt={user?.name || 'Officer'}
                  className="vs-topbar__avatar"
                />
                <span className="vs-topbar__officer-meta">
                  <strong>{user?.name || 'Officer Tan'}</strong>
                  <span>{user?.designation || 'Immigration Officer'}</span>
                </span>
                <ChevronDown size={14} aria-hidden="true" />
              </button>

              {profileOpen && (
                <div className="vs-topbar__popover vs-topbar__popover--sm vs-glass">
                  <Link
                    to="/profile"
                    className="vs-topbar__menu-link"
                    onClick={() => setProfileOpen(false)}
                  >
                    <User size={15} aria-hidden="true" />
                    <span>Officer Profile</span>
                  </Link>
                  <button
                    type="button"
                    className="vs-topbar__menu-link vs-topbar__menu-link--danger"
                    onClick={() => {
                      setProfileOpen(false);
                      logout();
                      navigate('/login');
                    }}
                  >
                    <span>Sign Out</span>
                  </button>
                </div>
              )}
            </div>
          </div>
        </header>

        {/* Page Content */}
        <main className="vs-dash-content">
          <div className="vs-page-banner">
            {/* Dark-mode atmospheric holographic passport + globe visual matching reference banners */}
            <div className="vs-page-banner__holo" aria-hidden="true">
              <div className="vs-banner-passport">
                <span>PASSPORT</span>
                <div className="vs-banner-passport__body">
                  <i />
                  <div className="lines">
                    <b />
                    <b />
                    <b />
                  </div>
                </div>
                <div className="vs-banner-passport__beam" />
              </div>
              <svg className="vs-banner-globe" viewBox="0 0 120 120">
                <defs>
                  <radialGradient id="bnrGlobe" cx="45%" cy="45%" r="55%">
                    <stop offset="0%" stopColor="#00D9FF" stopOpacity="0.45" />
                    <stop offset="65%" stopColor="#2589FF" stopOpacity="0.2" />
                    <stop offset="100%" stopColor="transparent" />
                  </radialGradient>
                </defs>
                <circle cx="60" cy="60" r="52" fill="url(#bnrGlobe)" />
                <circle cx="60" cy="60" r="42" fill="none" stroke="#00D9FF" strokeOpacity="0.55" strokeWidth="1" />
                <ellipse cx="60" cy="60" rx="42" ry="18" fill="none" stroke="#2589FF" strokeOpacity="0.5" strokeWidth="1" />
                <ellipse cx="60" cy="60" rx="18" ry="42" fill="none" stroke="#FF8A3D" strokeOpacity="0.5" strokeWidth="1" />
                <circle cx="82" cy="40" r="2.8" fill="#FF8A3D" />
                <circle cx="42" cy="74" r="2.4" fill="#00D9FF" />
              </svg>
            </div>

            <div className="vs-page-banner__left">
              {BannerIcon && (
                <span className="vs-page-banner__badge">
                  <BannerIcon size={22} aria-hidden="true" />
                </span>
              )}
              <div>
                <h1 className="vs-page-banner__title">
                  {title}{' '}
                  {accentTitle && <span className="gradient-accent-text">{accentTitle}</span>}
                </h1>
                {subtitle && <p className="vs-page-banner__subtitle">{subtitle}</p>}
              </div>
            </div>
            {headerActions && <div className="vs-page-banner__actions">{headerActions}</div>}
          </div>

          {children}
        </main>
      </div>

      {/* Functional Watchlist Modal */}
      <Modal
        isOpen={watchlistOpen}
        onClose={() => setWatchlistOpen(false)}
        title="Border Security Watchlist"
        subtitle="Active identity alerts cross-checked automatically during document screening"
        maxWidth="620px"
      >
        <div className="vs-watchlist-list">
          {WATCHLIST_ENTRIES.map((entry) => (
            <div key={entry.id} className="vs-watchlist-item">
              <div className="vs-watchlist-item__head">
                <span className="vs-watchlist-item__id">
                  <ShieldAlert size={15} aria-hidden="true" />
                  <strong>{entry.name}</strong> ({entry.documentNumber})
                </span>
                <RiskBadge level={entry.severity} />
              </div>
              <p>{entry.reason}</p>
              <span className="vs-watchlist-item__meta">
                Watchlist ID: {entry.id} • Flagged: {entry.flaggedAt}
              </span>
            </div>
          ))}
        </div>
      </Modal>
    </div>
  );
}
