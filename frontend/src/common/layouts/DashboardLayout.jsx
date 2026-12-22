import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Bell,
  Home,
  Menu,
} from 'lucide-react';
import Sidebar from '../components/Sidebar/Sidebar';
import ThemeToggle from '../components/ThemeToggle/ThemeToggle';
import { useAuth } from '../../hooks/useAuth';
import { useScreening } from '../../hooks/useScreening';
import { useTheme } from '../../hooks/useTheme';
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
  const { user } = useAuth();
  const { notifications, markNotificationsRead } = useScreening();
  const { isDark } = useTheme();

  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const notifWrapRef = useRef(null);

  useEffect(() => {
    const onKeyDown = (e) => {
      if (e.key === 'Escape') {
        setNotifOpen(false);
      }
    };

    const onPointerDown = (e) => {
      if (notifWrapRef.current && !notifWrapRef.current.contains(e.target)) {
        setNotifOpen(false);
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

  return (
    <div className={`vs-dash-shell ${collapsed ? 'is-collapsed' : ''}`}>
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((p) => !p)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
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
            <div ref={notifWrapRef} className="vs-topbar__notif-wrap">
              <button
                type="button"
                className="vs-topbar__icon-btn"
                onClick={() => {
                  setNotifOpen((p) => !p);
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

            <Link
              to="/profile"
              className="vs-topbar__avatar-link"
              title={user?.name || user?.email || 'Officer Profile'}
              aria-label={`Open profile for ${user?.name || user?.email || 'Officer'}`}
            >
              <img
                src={user?.avatarUrl || '/assets/images/officer-tan.jpg'}
                alt={user?.name || user?.email || 'Officer'}
                className="vs-topbar__avatar"
              />
            </Link>
          </div>
        </header>

        {/* Page Content */}
        <main className="vs-dash-content">
          <div className="vs-page-banner">
            {/* Custom theme-specific looping horizontal telemetry banner video */}
            <div className="vs-page-banner__bg" aria-hidden="true">
              <video
                key={isDark ? 'banner-dark' : 'banner-light'}
                className="vs-page-banner__video"
                autoPlay
                muted
                loop
                playsInline
                preload="auto"
                poster={
                  isDark
                    ? '/assets/images/banner-dark-poster.jpg'
                    : '/assets/images/banner-light-poster.jpg'
                }
              >
                <source
                  src={
                    isDark
                      ? '/assets/videos/banner-dark.mp4'
                      : '/assets/videos/banner-light.mp4'
                  }
                  type="video/mp4"
                />
              </video>
              <div className="vs-page-banner__scrim" />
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
    </div>
  );
}
