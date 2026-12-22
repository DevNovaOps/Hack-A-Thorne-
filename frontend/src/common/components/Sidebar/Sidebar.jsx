import { useRef, useState } from 'react';
import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  BarChart3,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FileSearch,
  FolderSearch,
  History,
  Home,
  Layers,
  LogOut,
  Pause,
  Play,
  ScanLine,
  ScanText,
  Settings,
  ShieldAlert,
  ShieldCheck,
  User,
  UserCheck,
} from 'lucide-react';
import BrandLogo from '../BrandLogo/BrandLogo';
import { SIDEBAR_SCREENING_MODULES, SIDEBAR_WORKSPACE_ITEMS } from '../../scripts/navigation';
import { useAuth } from '../../../hooks/useAuth';
import { useScreening } from '../../../hooks/useScreening';
import { useTheme } from '../../../hooks/useTheme';
import './Sidebar.css';

const ICON_MAP = {
  Home,
  ScanLine,
  FileSearch,
  ScanText,
  ShieldCheck,
  Layers,
  UserCheck,
  AlertTriangle,
  ClipboardCheck,
  History,
  FolderSearch,
  BarChart3,
  ShieldAlert,
  Settings,
};

export default function Sidebar({ collapsed, onToggleCollapse, mobileOpen, onCloseMobile }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { logout } = useAuth();
  const { addToast } = useScreening();
  const { isDark } = useTheme();

  const videoRef = useRef(null);
  const [videoPaused, setVideoPaused] = useState(false);
  const [workspaceOpen, setWorkspaceOpen] = useState(true);
  const [modulesOpen, setModulesOpen] = useState(true);

  const videoSrc = isDark
    ? '/assets/videos/sidebar-dark.mp4'
    : '/assets/videos/sidebar-light.mp4';
  const posterSrc = isDark
    ? '/assets/images/sidebar-dark-poster.jpg'
    : '/assets/images/sidebar-light-poster.jpg';

  const handleToggleVideo = () => {
    const el = videoRef.current;
    if (!el) return;
    if (el.paused) {
      el.play().catch(() => {});
      setVideoPaused(false);
    } else {
      el.pause();
      setVideoPaused(true);
    }
  };

  const handleLogout = () => {
    logout();
    addToast({ type: 'info', title: 'Signed Out', message: 'Officer session closed securely.' });
    navigate('/login');
  };

  const isScreeningRoute = pathname.startsWith('/screening');

  return (
    <>
      {mobileOpen && (
        <div
          className="vs-sidebar-backdrop"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}

      <aside
        className={`vs-sidebar ${collapsed ? 'is-collapsed' : ''} ${mobileOpen ? 'is-mobile-open' : ''}`}
        aria-label="Workspace navigation"
      >
        {/* Custom theme-specific looping ambient video background */}
        <div className="vs-sidebar__bg" aria-hidden="true">
          <video
            key={isDark ? 'dark' : 'light'}
            ref={videoRef}
            className="vs-sidebar__video"
            autoPlay={!videoPaused}
            muted
            loop
            playsInline
            preload="auto"
            poster={posterSrc}
          >
            <source src={videoSrc} type="video/mp4" />
          </video>
          <div className="vs-sidebar__video-overlay" />
        </div>

        <div className="vs-sidebar__top">
          <BrandLogo to="/dashboard" size={collapsed ? 'sm' : 'md'} />
          <div className="vs-sidebar__top-actions">
            {!collapsed && (
              <button
                type="button"
                className="vs-sidebar__icon-btn"
                onClick={handleToggleVideo}
                aria-label={videoPaused ? 'Play sidebar background video' : 'Pause sidebar background video'}
                title={videoPaused ? 'Play background animation' : 'Pause background animation'}
              >
                {videoPaused ? <Play size={12} /> : <Pause size={12} />}
              </button>
            )}
            <button
              type="button"
              className="vs-sidebar__icon-btn"
              onClick={onToggleCollapse}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            >
              {collapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
            </button>
          </div>
        </div>

        <nav className="vs-sidebar__nav">
          {/* Workspace section */}
          <button
            type="button"
            className={`vs-sidebar__section-toggle ${workspaceOpen ? 'is-open' : ''}`}
            onClick={() => setWorkspaceOpen((p) => !p)}
            aria-expanded={workspaceOpen}
          >
            <span>Workspace</span>
            <ChevronDown size={13} className="vs-sidebar__section-chevron" aria-hidden="true" />
          </button>

          {(workspaceOpen || collapsed) && (
            <ul className="vs-sidebar__list">
              {SIDEBAR_WORKSPACE_ITEMS.map((item) => {
                const Icon = ICON_MAP[item.icon] || Home;
                const isCaseChild = item.matchPrefix && pathname.startsWith(item.matchPrefix);

                return (
                  <li key={item.id}>
                    <NavLink
                      to={item.path}
                      onClick={onCloseMobile}
                      title={collapsed ? item.label : undefined}
                      className={({ isActive }) =>
                        `vs-sidebar__item ${isActive || isCaseChild ? 'is-active' : ''}`
                      }
                    >
                      <Icon size={18} className="vs-sidebar__icon" aria-hidden="true" />
                      <span className="vs-sidebar__label">{item.label}</span>
                    </NavLink>
                  </li>
                );
              })}
            </ul>
          )}

          {/* Screening Modules section */}
          <button
            type="button"
            className={`vs-sidebar__section-toggle ${modulesOpen || isScreeningRoute ? 'is-open' : ''}`}
            onClick={() => setModulesOpen((p) => !p)}
            aria-expanded={modulesOpen}
          >
            <span>Screening Modules</span>
            <ChevronDown size={13} className="vs-sidebar__section-chevron" aria-hidden="true" />
          </button>

          {(modulesOpen || collapsed) && (
            <ul className="vs-sidebar__list">
              {SIDEBAR_SCREENING_MODULES.map((item) => {
                const Icon = ICON_MAP[item.icon] || ScanLine;
                return (
                  <li key={item.id}>
                    <NavLink
                      to={item.path}
                      end
                      onClick={onCloseMobile}
                      title={collapsed ? item.label : undefined}
                      className={({ isActive }) =>
                        `vs-sidebar__item ${isActive ? 'is-active' : ''}`
                      }
                    >
                      <Icon size={17} className="vs-sidebar__icon" aria-hidden="true" />
                      <span className="vs-sidebar__label">{item.label}</span>
                    </NavLink>
                  </li>
                );
              })}
            </ul>
          )}
        </nav>

        <div className="vs-sidebar__footer">
          <NavLink
            to="/profile"
            onClick={onCloseMobile}
            title={collapsed ? 'Profile' : undefined}
            className={({ isActive }) => `vs-sidebar__item vs-sidebar__footer-item ${isActive ? 'is-active' : ''}`}
          >
            <User size={18} className="vs-sidebar__icon" aria-hidden="true" />
            <span className="vs-sidebar__label">Profile</span>
          </NavLink>

          <button
            type="button"
            className="vs-sidebar__item vs-sidebar__footer-item vs-sidebar__signout"
            onClick={handleLogout}
            title={collapsed ? 'Sign Out' : undefined}
          >
            <LogOut size={18} className="vs-sidebar__icon" aria-hidden="true" />
            <span className="vs-sidebar__label">Sign Out</span>
          </button>
        </div>
      </aside>
    </>
  );
}
