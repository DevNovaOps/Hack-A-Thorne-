import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Eye, FolderSearch, RefreshCw, ShieldAlert } from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import SearchBar from '../../common/components/SearchBar/SearchBar';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import DataTable from '../../common/components/DataTable/DataTable';
import Button from '../../common/components/Button/Button';
import PrivatePersonPhoto from '../../common/components/PrivatePersonPhoto/PrivatePersonPhoto';
import { useScreening } from '../../hooks/useScreening';

export default function Cases() {
  const navigate = useNavigate();
  const { cases, casesLoading, casesError, refreshCases } = useScreening();

  const [query, setQuery] = useState('');
  const [riskFilter, setRiskFilter] = useState('All');
  const [statusFilter, setStatusFilter] = useState('All');
  const [page, setPage] = useState(1);
  const pageSize = 10;

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    return cases.filter((c) => {
      const okStatus = statusFilter === 'All' || c.status === statusFilter;
      const okRisk = riskFilter === 'All' || c.riskLevel === riskFilter;
      const okQ =
        !q ||
        String(c.id || '').toLowerCase().includes(q) ||
        String(c.subjectName || '').toLowerCase().includes(q) ||
        String(c.documentNumber || '').toLowerCase().includes(q) ||
        String(c.documentType || '').toLowerCase().includes(q);
      return okStatus && okRisk && okQ;
    });
  }, [cases, query, riskFilter, statusFilter]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, totalPages);
  const rows = filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  const columns = [
    {
      key: 'id',
      label: 'Case ID',
      render: (row) => (
        <Link to={`/cases/${encodeURIComponent(row.id)}`} className="vs-case-link">
          {row.id}
        </Link>
      ),
    },
    {
      key: 'subjectName',
      label: 'Person / Document',
      render: (row) => (
        <div className="vs-hist-person">
          <PrivatePersonPhoto
            photoUrl={row.photoUrl}
            source={row.photoSource}
            alt={row.subjectName}
            size={38}
          />
          <div>
            <strong>{row.subjectName}</strong>
            <span>{row.documentNumber}</span>
          </div>
        </div>
      ),
    },
    { key: 'documentType', label: 'Document Type' },
    { key: 'screenedAt', label: 'Screening Date' },
    {
      key: 'riskLevel',
      label: 'Risk Level',
      render: (row) => (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '3px', alignItems: 'flex-start' }}>
          <RiskBadge
            level={row.riskLevel}
            label={row.isStaleRisk ? `${row.riskLevel} (Stale)` : row.riskLevel}
          />
          {row.watchlistMatchCount > 0 && (
            <span style={{ fontSize: '0.68rem', color: '#fbbf24', display: 'inline-flex', alignItems: 'center', gap: '3px' }}>
              <ShieldAlert size={11} aria-hidden="true" />
              {row.watchlistMatchCount} watchlist hit(s)
            </span>
          )}
        </div>
      ),
    },
    {
      key: 'status',
      label: 'Screening Status',
      render: (row) => <RiskBadge level={row.status} />,
    },
    {
      key: 'decision',
      label: 'Officer Decision',
      render: (row) => <RiskBadge level={row.decision} />,
    },
    {
      key: 'actions',
      label: 'Actions',
      render: (row) => (
        <Button
          size="sm"
          variant="secondary"
          onClick={() => navigate(`/cases/${encodeURIComponent(row.id)}`)}
        >
          <Eye size={14} aria-hidden="true" />
          <span>View Details</span>
        </Button>
      ),
    },
  ];

  return (
    <DashboardLayout
      title="Screening"
      accentTitle="Cases"
      subtitle="Database-backed case directory linking documents, biometrics, risk assessments, and officer decisions."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Cases' },
      ]}
      bannerIcon={FolderSearch}
      headerActions={
        <Button variant="secondary" size="sm" onClick={refreshCases} disabled={casesLoading}>
          <RefreshCw size={14} aria-hidden="true" />
          <span>{casesLoading ? 'Refreshing...' : 'Refresh'}</span>
        </Button>
      }
    >
      {casesError && (
        <div className="vs-status-banner is-error" role="alert" style={{ marginBottom: '16px' }}>
          <span>{casesError}</span>
        </div>
      )}

      <section className="vs-card vs-hist__filters" style={{ marginBottom: '16px' }}>
        <label className="vs-hist__filter-col">
          <span>Screening Status</span>
          <select
            className="vs-select"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="All">All Statuses</option>
            <option value="Pending">Pending</option>
            <option value="Queued">Queued</option>
            <option value="Processing">Processing</option>
            <option value="Completed">Completed</option>
            <option value="Failed">Failed</option>
          </select>
        </label>

        <label className="vs-hist__filter-col">
          <span>Risk Level</span>
          <select
            className="vs-select"
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="All">All Risk Levels</option>
            <option value="Not Calculated">Not Calculated</option>
            <option value="Low">Low</option>
            <option value="Moderate">Moderate</option>
            <option value="High">High</option>
            <option value="Critical">Critical</option>
          </select>
        </label>

        <div className="vs-hist__search-col">
          <span>Search Cases</span>
          <SearchBar
            value={query}
            onChange={(v) => {
              setQuery(v);
              setPage(1);
            }}
            placeholder="Search by Case ID, person name, masked document number..."
          />
        </div>
      </section>

      <section className="vs-card vs-hist__table-wrap">
        <DataTable columns={columns} rows={rows} />
        <div className="vs-hist__pagination">
          <span className="vs-hist__count">
            Showing {rows.length} of {filtered.length} cases
          </span>
          <div className="vs-hist__pages">
            <Button
              variant="secondary"
              size="sm"
              disabled={currentPage <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              Prev
            </Button>
            <span style={{ fontSize: '0.82rem', padding: '0 8px' }}>
              Page {currentPage} of {totalPages}
            </span>
            <Button
              variant="secondary"
              size="sm"
              disabled={currentPage >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            >
              Next
            </Button>
          </div>
        </div>
      </section>
    </DashboardLayout>
  );
}
