import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { LogOut, Save, ShieldCheck, User } from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import Input from '../../common/components/Input/Input';
import Button from '../../common/components/Button/Button';
import ThemeToggle from '../../common/components/ThemeToggle/ThemeToggle';
import { useAuth } from '../../hooks/useAuth';
import { useScreening } from '../../hooks/useScreening';
import { OFFICER_CLEARANCE_NOTE } from './Profile.js';
import './Profile.css';

export default function Profile() {
  const navigate = useNavigate();
  const { user, updateOfficerProfile, logout } = useAuth();
  const { addToast } = useScreening();

  const [name, setName] = useState(user?.name || 'Officer Tan');
  const [designation, setDesignation] = useState(
    user?.designation || 'Senior Immigration Screening Officer'
  );
  const [checkpoint, setCheckpoint] = useState(
    user?.checkpoint || 'Terminal 3 — International Arrivals'
  );
  const [saving, setSaving] = useState(false);

  const handleSave = async (e) => {
    e.preventDefault();
    if (!name.trim() || !checkpoint.trim()) {
      addToast({
        type: 'error',
        title: 'Missing Fields',
        message: 'Display name and checkpoint location are required.',
      });
      return;
    }

    try {
      setSaving(true);
      await updateOfficerProfile({
        name: name.trim(),
        designation: designation.trim() || 'Immigration Screening Officer',
        checkpoint: checkpoint.trim(),
      });
      addToast({
        type: 'success',
        title: 'Profile Updated',
        message: 'Officer workspace preferences saved.',
      });
    } catch (err) {
      addToast({
        type: 'error',
        title: 'Update Failed',
        message: err.message || 'Could not update profile.',
      });
    } finally {
      setSaving(false);
    }
  };

  const handleSignOut = async () => {
    await logout();
    navigate('/login');
  };

  return (
    <DashboardLayout
      title="Officer"
      accentTitle="Profile"
      subtitle="Manage your officer workspace information, checkpoint assignment, and appearance."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Profile' },
      ]}
      bannerIcon={User}
    >
      <div className="vs-profile__grid">
        {/* Identity Card */}
        <section className="vs-card vs-card--glow-blue vs-profile__card">
          <div className="vs-profile__hero">
            <img
              src={user?.avatarUrl || '/assets/images/officer-tan.jpg'}
              alt={user?.name || 'Officer'}
              className="vs-profile__avatar"
            />
            <div>
              <h2>{user?.name || 'Officer Tan'}</h2>
              <p>{user?.designation || 'Senior Immigration Screening Officer'}</p>
              <span className="vs-profile__badge">
                <ShieldCheck size={14} aria-hidden="true" />
                Badge #{user?.badgeNumber || 'VS-BDR-4108'}
              </span>
            </div>
          </div>

          <dl className="vs-kv-list">
            <div>
              <dt>Official Email</dt>
              <dd>{user?.email || 'officer.tan@verishield.gov'}</dd>
            </div>
            <div>
              <dt>Designation</dt>
              <dd>{designation}</dd>
            </div>
            <div>
              <dt>Assigned Checkpoint</dt>
              <dd>{checkpoint}</dd>
            </div>
          </dl>

          <p className="vs-profile__note">{OFFICER_CLEARANCE_NOTE}</p>
        </section>

        {/* Editable Preferences + Theme */}
        <section className="vs-card vs-card--glow-purple vs-profile__card">
          <h2>Officer Workspace Settings</h2>

          <form onSubmit={handleSave} className="vs-profile__form">
            <Input
              label="Display Name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              required
            />
            <Input
              label="Designation"
              value={designation}
              onChange={(e) => setDesignation(e.target.value)}
            />
            <Input
              label="Checkpoint Location"
              value={checkpoint}
              onChange={(e) => setCheckpoint(e.target.value)}
              required
            />

            <div className="vs-profile__theme-row">
              <div>
                <strong>Interface Theme</strong>
                <span>Switch between midnight cyber dark and light modes</span>
              </div>
              <ThemeToggle />
            </div>

            <div className="vs-profile__actions">
              <Button type="submit" variant="primary" disabled={saving}>
                <Save size={15} aria-hidden="true" />
                <span>{saving ? 'Saving...' : 'Save Changes'}</span>
              </Button>
              <Button type="button" variant="danger" onClick={handleSignOut}>
                <LogOut size={15} aria-hidden="true" />
                <span>Sign Out</span>
              </Button>
            </div>
          </form>
        </section>
      </div>
    </DashboardLayout>
  );
}
