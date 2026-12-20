import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  Archive,
  CheckCircle2,
  Edit3,
  Eye,
  Plus,
  Power,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import SearchBar from '../../common/components/SearchBar/SearchBar';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import Input from '../../common/components/Input/Input';
import { useScreening } from '../../hooks/useScreening';
import {
  createWatchlistEntry,
  fetchWatchlistEntries,
  updateWatchlistEntry,
  updateWatchlistEntryStatus,
} from '../../services/watchlistService';
import './Watchlist.css';

const EMPTY_FORM = {
  subject_name: '',
  document_number: '',
  document_type: 'PASSPORT',
  severity: 'HIGH',
  reason: '',
  supporting_reference: '',
};

function labelSeverity(sev) {
  const s = String(sev || '').toUpperCase();
  if (s === 'CRITICAL') return 'High';
  if (s === 'HIGH') return 'High';
  if (s === 'MEDIUM') return 'Medium';
  return 'Low';
}

export default function Watchlist() {
  const { addToast } = useScreening();
  const [entries, setEntries] = useState([]);
  const [pagination, setPagination] = useState({ page: 1, total: 0, total_pages: 1 });
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const [query, setQuery] = useState('');
  const [severityFilter, setSeverityFilter] = useState('ALL');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [page, setPage] = useState(1);

  const [formOpen, setFormOpen] = useState(false);
  const [editingEntry, setEditingEntry] = useState(null);
  const [formData, setFormData] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [detailEntry, setDetailEntry] = useState(null);

  const loadEntries = useCallback(async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const data = await fetchWatchlistEntries({
        q: query,
        severity: severityFilter,
        status: statusFilter,
        page,
        pageSize: 12,
      });
      setEntries(Array.isArray(data?.entries) ? data.entries : []);
      if (data?.pagination) setPagination(data.pagination);
    } catch (err) {
      setErrorMsg(err?.message || 'Unable to load watchlist entries.');
    } finally {
      setLoading(false);
    }
  }, [query, severityFilter, statusFilter, page]);

  useEffect(() => {
    loadEntries();
  }, [loadEntries]);

  const openCreateModal = () => {
    setEditingEntry(null);
    setFormData(EMPTY_FORM);
    setFormOpen(true);
  };

  const openEditModal = (entry) => {
    setEditingEntry(entry);
    setFormData({
      subject_name: entry.subject_name || '',
      document_number: '',
      document_type: entry.document_type || 'PASSPORT',
      severity: entry.severity || 'HIGH',
      reason: entry.reason || '',
      supporting_reference: entry.supporting_reference || '',
    });
    setFormOpen(true);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!formData.subject_name.trim() || !formData.reason.trim()) {
      addToast({ type: 'error', title: 'Missing Details', message: 'Subject name and alert reason are required.' });
      return;
    }
    setSaving(true);
    try {
      if (editingEntry) {
        const payload = {
          subject_name: formData.subject_name.trim(),
          document_type: formData.document_type,
          severity: formData.severity,
          reason: formData.reason.trim(),
          supporting_reference: formData.supporting_reference.trim(),
        };
        if (formData.document_number.trim()) {
          payload.document_number = formData.document_number.trim();
        }
        const updated = await updateWatchlistEntry(editingEntry.id, payload);
        addToast({ type: 'success', title: 'Watchlist Updated', message: `${updated.watchlist_id} saved.` });
      } else {
        const created = await createWatchlistEntry({
          subject_name: formData.subject_name.trim(),
          document_number: formData.document_number.trim(),
          document_type: formData.document_type,
          severity: formData.severity,
          reason: formData.reason.trim(),
          supporting_reference: formData.supporting_reference.trim(),
        });
        addToast({
          type: 'success',
          title: 'Watchlist Alert Added',
          message: `${created.watchlist_id} persisted to database.`,
        });
      }
      setFormOpen(false);
      await loadEntries();
    } catch (err) {
      addToast({ type: 'error', title: 'Save Failed', message: err?.message || 'Unable to save watchlist alert.' });
    } finally {
      setSaving(false);
    }
  };

  const handleStatusChange = async (entry, nextStatus) => {
    try {
      const updated = await updateWatchlistEntryStatus(entry.id, nextStatus);
      addToast({
        type: 'info',
        title: 'Status Updated',
        message: `${updated.watchlist_id} is now ${nextStatus}.`,
      });
      if (detailEntry?.id === entry.id) setDetailEntry(updated);
      await loadEntries();
    } catch (err) {
      addToast({ type: 'error', title: 'Update Failed', message: err?.message || 'Unable to change status.' });
    }
  };

  return (
    <DashboardLayout
      title="Security"
      accentTitle="Watchlist"
      subtitle="Database-backed identity alerts cross-checked against screenings with mandatory officer review."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Watchlist' },
      ]}
      bannerIcon={ShieldAlert}
      headerActions={
        <>
          <Button variant="secondary" size="sm" onClick={loadEntries} disabled={loading}>
            <RefreshCw size={14} aria-hidden="true" />
            <span>Refresh</span>
          </Button>
          <Button variant="primary" size="sm" onClick={openCreateModal}>
            <Plus size={14} aria-hidden="true" />
            <span>Add Watchlist Alert</span>
          </Button>
        </>
      }
    >
      {errorMsg && (
        <div className="vs-status-banner is-error" role="alert" style={{ marginBottom: '16px' }}>
          <AlertTriangle size={16} aria-hidden="true" />
          <span>{errorMsg}</span>
        </div>
      )}

      <section className="vs-card vs-watchlist__controls">
        <div className="vs-watchlist__search">
          <SearchBar
            value={query}
            onChange={(v) => {
              setQuery(v);
              setPage(1);
            }}
            placeholder="Search by name, masked document number, reason, or watchlist ID..."
          />
        </div>

        <select
          className="vs-select"
          value={severityFilter}
          onChange={(e) => {
            setSeverityFilter(e.target.value);
            setPage(1);
          }}
          aria-label="Filter by severity"
        >
          <option value="ALL">All Severities</option>
          <option value="CRITICAL">Critical</option>
          <option value="HIGH">High Severity</option>
          <option value="MEDIUM">Medium Severity</option>
          <option value="LOW">Low Severity</option>
        </select>

        <select
          className="vs-select"
          value={statusFilter}
          onChange={(e) => {
            setStatusFilter(e.target.value);
            setPage(1);
          }}
          aria-label="Filter by status"
        >
          <option value="ALL">All Statuses</option>
          <option value="ACTIVE">Active</option>
          <option value="INACTIVE">Inactive</option>
          <option value="ARCHIVED">Archived</option>
        </select>
      </section>

      <section className="vs-watchlist__grid">
        {loading && entries.length === 0 ? (
          <div className="vs-card vs-watchlist__empty">
            <p>Loading watchlist records from database...</p>
          </div>
        ) : entries.length === 0 ? (
          <div className="vs-card vs-watchlist__empty">
            <AlertTriangle size={24} aria-hidden="true" />
            <p>No watchlist entries exist in the database for the active filters.</p>
            <Button variant="primary" size="sm" onClick={openCreateModal}>
              <Plus size={14} aria-hidden="true" />
              <span>Add Watchlist Alert</span>
            </Button>
          </div>
        ) : (
          entries.map((entry) => (
            <article key={entry.id} className="vs-card vs-card--glow-blue vs-watchlist-card">
              <div className="vs-watchlist-card__head">
                <span className="vs-watchlist-card__id">
                  <ShieldAlert size={16} aria-hidden="true" />
                  <strong>{entry.subject_name}</strong>
                </span>
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  <RiskBadge level={labelSeverity(entry.severity)} label={entry.severity} />
                  <RiskBadge level={entry.status === 'ACTIVE' ? 'Completed' : 'Pending'} label={entry.status} />
                </div>
              </div>

              <div className="vs-watchlist-card__doc">
                ID: <strong>{entry.watchlist_id}</strong> · Doc ({entry.document_type}):{' '}
                <strong>{entry.document_number_masked || 'Name-only alert'}</strong>
              </div>

              <p className="vs-watchlist-card__reason">{entry.reason}</p>

              <div className="vs-watchlist-card__foot" style={{ flexWrap: 'wrap', gap: '8px' }}>
                <span>
                  Updated {new Date(entry.updated_at).toLocaleDateString()} · {entry.match_count || 0} match(es)
                </span>
                <div style={{ display: 'flex', gap: '6px', flexWrap: 'wrap' }}>
                  <Button size="sm" variant="secondary" onClick={() => setDetailEntry(entry)}>
                    <Eye size={12} aria-hidden="true" />
                    <span>Details</span>
                  </Button>
                  <Button size="sm" variant="secondary" onClick={() => openEditModal(entry)}>
                    <Edit3 size={12} aria-hidden="true" />
                    <span>Edit</span>
                  </Button>
                  {entry.status === 'ACTIVE' ? (
                    <Button size="sm" variant="secondary" onClick={() => handleStatusChange(entry, 'INACTIVE')}>
                      <Power size={12} aria-hidden="true" />
                      <span>Deactivate</span>
                    </Button>
                  ) : entry.status === 'INACTIVE' ? (
                    <Button size="sm" variant="primary" onClick={() => handleStatusChange(entry, 'ACTIVE')}>
                      <CheckCircle2 size={12} aria-hidden="true" />
                      <span>Activate</span>
                    </Button>
                  ) : null}
                  {entry.status !== 'ARCHIVED' && (
                    <Button size="sm" variant="danger" onClick={() => handleStatusChange(entry, 'ARCHIVED')}>
                      <Archive size={12} aria-hidden="true" />
                      <span>Archive</span>
                    </Button>
                  )}
                </div>
              </div>
            </article>
          ))
        )}
      </section>

      {pagination.total_pages > 1 && (
        <div className="vs-hist__pagination" style={{ marginTop: '16px' }}>
          <span className="vs-hist__count">
            Showing {entries.length} of {pagination.total} entries
          </span>
          <div className="vs-hist__pages">
            <Button variant="secondary" size="sm" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
              Prev
            </Button>
            <span style={{ padding: '0 8px', fontSize: '0.82rem' }}>
              Page {pagination.page} of {pagination.total_pages}
            </span>
            <Button variant="secondary" size="sm" disabled={page >= pagination.total_pages} onClick={() => setPage((p) => p + 1)}>
              Next
            </Button>
          </div>
        </div>
      )}

      {/* Create / Edit Modal */}
      <Modal
        isOpen={formOpen}
        onClose={() => setFormOpen(false)}
        title={editingEntry ? `Edit Watchlist Alert — ${editingEntry.watchlist_id}` : 'Add Watchlist Alert'}
        subtitle="Identifiers are stored masked with a SHA-256 lookup hash for privacy."
        maxWidth="520px"
      >
        <form onSubmit={handleSubmit} className="vs-watchlist__form">
          <Input
            label="Subject Full Name"
            value={formData.subject_name}
            onChange={(e) => setFormData((p) => ({ ...p, subject_name: e.target.value }))}
            placeholder="e.g., JOHN DOE"
            required
          />
          <Input
            label={editingEntry ? 'Replace Document Number (leave blank to keep existing)' : 'Document Number (optional for name-only alert)'}
            value={formData.document_number}
            onChange={(e) => setFormData((p) => ({ ...p, document_number: e.target.value }))}
            placeholder="e.g., P98421045"
          />
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '10px' }}>
            <label className="vs-field">
              <span className="vs-field__label">Document Type</span>
              <select
                className="vs-field__input"
                value={formData.document_type}
                onChange={(e) => setFormData((p) => ({ ...p, document_type: e.target.value }))}
              >
                <option value="PASSPORT">Passport</option>
                <option value="VISA">Visa</option>
                <option value="NATIONAL_ID">National ID</option>
                <option value="AADHAAR">Aadhaar</option>
                <option value="DRIVING_LICENSE">Driving Licence</option>
                <option value="PERMIT">Permit</option>
                <option value="OTHER">Other</option>
              </select>
            </label>
            <label className="vs-field">
              <span className="vs-field__label">Severity *</span>
              <select
                className="vs-field__input"
                value={formData.severity}
                onChange={(e) => setFormData((p) => ({ ...p, severity: e.target.value }))}
              >
                <option value="CRITICAL">Critical</option>
                <option value="HIGH">High</option>
                <option value="MEDIUM">Medium</option>
                <option value="LOW">Low</option>
              </select>
            </label>
          </div>
          <label className="vs-field">
            <span className="vs-field__label">Alert Reason *</span>
            <textarea
              rows={3}
              className="vs-textarea"
              value={formData.reason}
              onChange={(e) => setFormData((p) => ({ ...p, reason: e.target.value }))}
              placeholder="Describe the authorized watchlist alert basis..."
              required
            />
          </label>
          <Input
            label="Supporting Reference / Case Notice"
            value={formData.supporting_reference}
            onChange={(e) => setFormData((p) => ({ ...p, supporting_reference: e.target.value }))}
            placeholder="e.g., Bulletin #2026-044"
          />
          <div className="vs-modal-actions">
            <Button variant="secondary" onClick={() => setFormOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" disabled={saving}>
              {saving ? 'Saving...' : editingEntry ? 'Save Changes' : 'Add Alert'}
            </Button>
          </div>
        </form>
      </Modal>

      {/* Alert Details Modal */}
      <Modal
        isOpen={Boolean(detailEntry)}
        onClose={() => setDetailEntry(null)}
        title={detailEntry ? detailEntry.watchlist_id : 'Alert Details'}
        subtitle={detailEntry ? `${detailEntry.subject_name} · ${detailEntry.status}` : ''}
        maxWidth="520px"
      >
        {detailEntry && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: '10px', fontSize: '0.85rem' }}>
            <div><strong>Masked Document Number:</strong> {detailEntry.document_number_masked || 'None (name-only)'}</div>
            <div><strong>Document Type:</strong> {detailEntry.document_type}</div>
            <div><strong>Severity:</strong> {detailEntry.severity}</div>
            <div><strong>Reason:</strong> {detailEntry.reason}</div>
            <div><strong>Supporting Reference:</strong> {detailEntry.supporting_reference || '—'}</div>
            <div><strong>Created By:</strong> {detailEntry.created_by_name} · {new Date(detailEntry.created_at).toLocaleString()}</div>
            <div><strong>Last Updated By:</strong> {detailEntry.updated_by_name} · {new Date(detailEntry.updated_at).toLocaleString()}</div>
            <div><strong>Linked Screening Matches:</strong> {detailEntry.match_count || 0}</div>
            <div className="vs-modal-actions">
              <Link to="/cases" className="vs-table-link">View Screening Cases</Link>
              <Button variant="primary" onClick={() => setDetailEntry(null)}>Close</Button>
            </div>
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
}
