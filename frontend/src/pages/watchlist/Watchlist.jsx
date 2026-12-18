import { useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, Plus, ShieldAlert } from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import SearchBar from '../../common/components/SearchBar/SearchBar';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import Input from '../../common/components/Input/Input';
import { WATCHLIST_ENTRIES } from '../../data/mockDocuments';
import { useScreening } from '../../hooks/useScreening';
import './Watchlist.css';

export default function Watchlist() {
  const { addToast } = useScreening();
  const [entries, setEntries] = useState(WATCHLIST_ENTRIES);
  const [query, setQuery] = useState('');
  const [severityFilter, setSeverityFilter] = useState('All');
  const [addOpen, setAddOpen] = useState(false);

  const [newName, setNewName] = useState('');
  const [newDocNumber, setNewDocNumber] = useState('');
  const [newReason, setNewReason] = useState('');
  const [newSeverity, setNewSeverity] = useState('High');

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return entries.filter((entry) => {
      const okSeverity = severityFilter === 'All' || entry.severity === severityFilter;
      const okQuery =
        !q ||
        entry.name.toLowerCase().includes(q) ||
        entry.documentNumber.toLowerCase().includes(q) ||
        entry.id.toLowerCase().includes(q) ||
        entry.reason.toLowerCase().includes(q);
      return okSeverity && okQuery;
    });
  }, [entries, query, severityFilter]);

  const handleAddEntry = (e) => {
    e.preventDefault();
    if (!newName.trim() || !newDocNumber.trim() || !newReason.trim()) {
      addToast({
        type: 'error',
        title: 'Missing Details',
        message: 'Name, document number, and alert reason are required.',
      });
      return;
    }

    const timestamp = new Date().toLocaleString('en-GB', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });

    const created = {
      id: `WL-${Math.floor(100 + Math.random() * 900)}`,
      name: newName.trim().toUpperCase(),
      documentNumber: newDocNumber.trim().toUpperCase(),
      reason: newReason.trim(),
      severity: newSeverity,
      flaggedAt: timestamp,
    };

    setEntries((prev) => [created, ...prev]);
    setNewName('');
    setNewDocNumber('');
    setNewReason('');
    setNewSeverity('High');
    setAddOpen(false);
    addToast({
      type: 'success',
      title: 'Watchlist Entry Added',
      message: `${created.name} (${created.documentNumber}) added to active alerts.`,
    });
  };

  return (
    <DashboardLayout
      title="Security"
      accentTitle="Watchlist"
      subtitle="Active identity alerts cross-checked automatically during document screening."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Watchlist' },
      ]}
      bannerIcon={ShieldAlert}
      headerActions={
        <Button variant="primary" size="sm" onClick={() => setAddOpen(true)}>
          <Plus size={14} aria-hidden="true" />
          <span>Add Watchlist Alert</span>
        </Button>
      }
    >
      <section className="vs-card vs-watchlist__controls">
        <div className="vs-watchlist__search">
          <SearchBar
            value={query}
            onChange={setQuery}
            placeholder="Search by name, document number, or watchlist ID..."
          />
        </div>

        <select
          className="vs-select"
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          aria-label="Filter by severity"
        >
          <option value="All">All Severities</option>
          <option value="High">High Severity</option>
          <option value="Medium">Medium Severity</option>
        </select>
      </section>

      <section className="vs-watchlist__grid">
        {filtered.length === 0 ? (
          <div className="vs-card vs-watchlist__empty">
            <AlertTriangle size={24} aria-hidden="true" />
            <p>No watchlist entries match the active filter.</p>
          </div>
        ) : (
          filtered.map((entry) => (
            <article key={entry.id} className="vs-card vs-card--glow-blue vs-watchlist-card">
              <div className="vs-watchlist-card__head">
                <span className="vs-watchlist-card__id">
                  <ShieldAlert size={16} aria-hidden="true" />
                  <strong>{entry.name}</strong>
                </span>
                <RiskBadge level={entry.severity} />
              </div>

              <div className="vs-watchlist-card__doc">
                Document No.: <strong>{entry.documentNumber}</strong>
              </div>

              <p className="vs-watchlist-card__reason">{entry.reason}</p>

              <div className="vs-watchlist-card__foot">
                <span>
                  {entry.id} • Flagged {entry.flaggedAt}
                </span>
                <Link to="/screening/new" className="vs-table-link">
                  Screen Document
                </Link>
              </div>
            </article>
          ))
        )}
      </section>

      <Modal
        isOpen={addOpen}
        onClose={() => setAddOpen(false)}
        title="Add Watchlist Alert"
        subtitle="Register a flagged identity or document number for checkpoint screening"
        maxWidth="480px"
      >
        <form onSubmit={handleAddEntry} className="vs-watchlist__form">
          <Input
            label="Subject Full Name"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="e.g., JOHN DOE"
            required
          />
          <Input
            label="Document Number"
            value={newDocNumber}
            onChange={(e) => setNewDocNumber(e.target.value)}
            placeholder="e.g., P98421045"
            required
          />
          <label className="vs-field">
            <span className="vs-field__label">Severity *</span>
            <select
              className="vs-field__input"
              value={newSeverity}
              onChange={(e) => setNewSeverity(e.target.value)}
            >
              <option value="High">High</option>
              <option value="Medium">Medium</option>
            </select>
          </label>
          <label className="vs-field">
            <span className="vs-field__label">Alert Reason *</span>
            <textarea
              rows={3}
              className="vs-textarea"
              value={newReason}
              onChange={(e) => setNewReason(e.target.value)}
              placeholder="Describe watchlist match reason..."
              required
            />
          </label>
          <div className="vs-modal-actions">
            <Button variant="secondary" onClick={() => setAddOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Add Alert
            </Button>
          </div>
        </form>
      </Modal>
    </DashboardLayout>
  );
}
