import { NavLink, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  BarChart3,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  FileSearch,
  FolderSearch,
  History,
  Home,
  Layers,
  LogOut,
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

  const handleLogout = () => {
    logout();
    addToast({ type: 'info', title: 'Signed Out', message: 'Officer session closed securely.' });
    navigate('/login');
  };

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
        {/* Ambient wireframe globe decoration bottom-left matching references */}
        <svg className="vs-sidebar__globe" viewBox="0 0 220 220" aria-hidden="true">
          <defs>
            <radialGradient id="sbGlobeGlow" cx="35%" cy="65%" r="65%">
              <stop offset="0%" stopColor="var(--primary-blue)" stopOpacity="0.45" />
              <stop offset="60%" stopColor="var(--cyan)" stopOpacity="0.18" />
              <stop offset="100%" stopColor="transparent" />
            </radialGradient>
          </defs>
          <circle cx="88" cy="142" r="96" fill="url(#sbGlobeGlow)" />
          <circle cx="88" cy="142" r="78" fill="none" stroke="var(--cyan)" strokeOpacity="0.32" strokeWidth="1" />
          <ellipse cx="88" cy="142" rx="78" ry="30" fill="none" stroke="var(--primary-blue)" strokeOpacity="0.35" strokeWidth="1" />
          <ellipse cx="88" cy="142" rx="34" ry="78" fill="none" stroke="var(--orange)" strokeOpacity="0.32" strokeWidth="1" />
          <circle cx="132" cy="106" r="3" fill="var(--orange)" />
          <circle cx="62" cy="96" r="2.5" fill="var(--cyan)" />
          <circle cx="118" cy="164" r="2.5" fill="var(--orange)" />
        </svg>

        <div className="vs-sidebar__top">
          <BrandLogo to="/dashboard" size={collapsed ? 'sm' : 'md'} />
          <button
            type="button"
            className="vs-sidebar__collapse-btn"
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            {collapsed ? <ChevronRight size={15} /> : <ChevronLeft size={15} />}
          </button>
        </div>

        <nav className="vs-sidebar__nav">
          <div className="vs-sidebar__section-title">Workspace</div>
          <ul>
            {SIDEBAR_WORKSPACE_ITEMS.map((item) => {
              const Icon = ICON_MAP[item.icon] || Home;
              const isCaseChild = item.matchPrefix && pathname.startsWith(item.matchPrefix);

              return (
                <li key={item.id}>
                  <NavLink
                    to={item.path}
                    onClick={onCloseMobile}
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

          <div className="vs-sidebar__section-title">Screening Modules</div>
          <ul>
            {SIDEBAR_SCREENING_MODULES.map((item) => {
              const Icon = ICON_MAP[item.icon] || ScanLine;
              return (
                <li key={item.id}>
                  <NavLink
                    to={item.path}
                    end
                    onClick={onCloseMobile}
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
        </nav>

        <div className="vs-sidebar__footer">
          <NavLink
            to="/profile"
            onClick={onCloseMobile}
            className={({ isActive }) => `vs-sidebar__item ${isActive ? 'is-active' : ''}`}
          >
            <User size={18} className="vs-sidebar__icon" aria-hidden="true" />
            <span className="vs-sidebar__label">Profile</span>
          </NavLink>

          <button type="button" className="vs-sidebar__item" onClick={handleLogout}>
            <LogOut size={18} className="vs-sidebar__icon" aria-hidden="true" />
            <span className="vs-sidebar__label">Sign Out</span>
          </button>
        </div>
      </aside>
    </>
  );
}
