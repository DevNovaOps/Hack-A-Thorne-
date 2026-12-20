import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  Eye,
  FileSpreadsheet,
  Flag,
  History,
  RefreshCw,
  ScanText,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import StatCard from '../../common/components/StatCard/StatCard';
import SearchBar from '../../common/components/SearchBar/SearchBar';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import DataTable from '../../common/components/DataTable/DataTable';
import Button from '../../common/components/Button/Button';
import PrivatePersonPhoto from '../../common/components/PrivatePersonPhoto/PrivatePersonPhoto';
import { useScreening } from '../../hooks/useScreening';
import { downloadJson, exportCsv } from '../../common/scripts/common';
import {
  HISTORY_DOC_FILTERS,
  HISTORY_RISK_FILTERS,
  HISTORY_STATUS_FILTERS,
} from './ScreeningHistory.js';
import './ScreeningHistory.css';

function getCaseTimestampMs(record) {
  if (typeof record.createdTimestamp === 'number') return record.createdTimestamp;
  const parsed = Date.parse(String(record.screenedAt || '').replace(',', ''));
  return Number.isFinite(parsed) ? parsed : 0;
}

export default function ScreeningHistory() {
  const navigate = useNavigate();
  const { cases, addToast } = useScreening();

  const [query, setQuery] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [riskFilter, setRiskFilter] = useState('All');
  const [docFilter, setDocFilter] = useState('All');
  const [dateFilter, setDateFilter] = useState('all');
  const [sortKey, setSortKey] = useState('screenedAt');
  const [sortDir, setSortDir] = useState('desc');
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(5);

  const latestCaseTimeMs = useMemo(() => {
    if (!cases.length) return 0;
    return Math.max(...cases.map(getCaseTimestampMs));
  }, [cases]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    const list = cases.filter((c) => {
      const okStatus = statusFilter === 'All' || c.status === statusFilter;
      const okRisk = riskFilter === 'All' || c.riskLevel === riskFilter;
      const okDoc = docFilter === 'All' || c.documentType === docFilter;
      const okQ =
        !q ||
        String(c.id || '').toLowerCase().includes(q) ||
        String(c.subjectName || '').toLowerCase().includes(q) ||
        String(c.documentNumber || '').toLowerCase().includes(q);

      let okDate = true;
      if (dateFilter !== 'all' && latestCaseTimeMs > 0) {
        const ts = getCaseTimestampMs(c);
        const maxDays = dateFilter === '7d' ? 7 : 30;
        okDate = latestCaseTimeMs - ts <= maxDays * 24 * 60 * 60 * 1000;
      }

      return okStatus && okRisk && okDoc && okQ && okDate;
    });

    return [...list].sort((a, b) => {
      const factor = sortDir === 'asc' ? 1 : -1;
      if (sortKey === 'screenedAt') {
        return (getCaseTimestampMs(a) - getCaseTimestampMs(b)) * factor;
      }
      return String(a[sortKey] || '').localeCompare(String(b[sortKey] || '')) * factor;
    });
  }, [cases, query, statusFilter, riskFilter, docFilter, dateFilter, latestCaseTimeMs, sortKey, sortDir]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  const currentPage = Math.min(page, totalPages);
  const paginatedRows = filtered.slice((currentPage - 1) * pageSize, currentPage * pageSize);

  const handleSort = (key) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir('asc');
    }
  };

  const handleResetFilters = () => {
    setQuery('');
    setStatusFilter('All');
    setRiskFilter('All');
    setDocFilter('All');
    setDateFilter('all');
    setPage(1);
    addToast({ type: 'info', title: 'Filters Reset', message: 'Showing all screening records.' });
  };

  const handleExportCsv = () => {
    if (filtered.length === 0) {
      addToast({ type: 'info', title: 'Nothing to Export', message: 'No rows match the active filter.' });
      return;
    }
    const flatRows = filtered.map((c) => ({
      caseId: c.id,
      subjectName: c.subjectName,
      documentNumber: c.documentNumber,
      documentType: c.documentType,
      nationality: c.nationality,
      screenedAt: c.screenedAt,
      riskScore: c.riskScore,
      riskLevel: c.riskLevel,
      status: c.status,
      decision: c.decision,
      officer: c.officer,
    }));
    exportCsv(flatRows, 'verishield-screening-history.csv');
  };

  const columns = [
    {
      key: 'id',
      label: 'Case ID',
      sortable: true,
      render: (row) => (
        <Link to={`/cases/${row.id}`} className="vs-case-link">
          {row.id}
        </Link>
      ),
    },
    {
      key: 'subjectName',
      label: 'Person / Document',
      sortable: true,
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
    { key: 'documentType', label: 'Document Type', sortable: true },
    { key: 'screenedAt', label: 'Screening Date', sortable: true },
    {
      key: 'riskLevel',
      label: 'Risk Level',
      sortable: true,
      render: (row) => (
        <RiskBadge
          level={row.riskLevel}
          label={row.isStaleRisk ? `${row.riskLevel} (Stale)` : row.riskLevel}
        />
      ),
    },
    {
      key: 'status',
      label: 'Status',
      render: (row) => <RiskBadge level={row.status} />,
    },
    {
      key: 'decision',
      label: 'Decision',
      render: (row) => <RiskBadge level={row.decision} />,
    },
    {
      key: 'actions',
      label: 'Actions',
      render: (row) => (
        <button
          type="button"
          className="vs-hist-action-btn"
          onClick={() => navigate(`/cases/${row.id}`)}
          title="View Case Details"
          aria-label={`View details for ${row.id}`}
        >
          <Eye size={15} />
        </button>
      ),
    },
  ];

  const completedCount = cases.filter((c) => c.status === 'Completed' || c.status === 'Cleared').length;
  const pendingCount = cases.filter(
    (c) => c.status === 'Pending' || c.status === 'Queued' || c.status === 'Processing' || c.status === 'Flagged'
  ).length;
  const failedCount = cases.filter((c) => c.status === 'Failed' || c.riskLevel === 'High').length;

  return (
    <DashboardLayout
      title="Screening"
      accentTitle="History"
      subtitle="Search, filter, sort, and export past document screening records."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening History' },
      ]}
      bannerIcon={History}
      headerActions={
        <>
          <Button
            variant="secondary"
            size="sm"
            onClick={handleExportCsv}
          >
            <FileSpreadsheet size={14} aria-hidden="true" />
            <span>Export CSV</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => downloadJson(filtered, 'verishield-screening-history.json')}
          >
            <Download size={14} aria-hidden="true" />
            <span>Download JSON</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={handleResetFilters}>
            <RefreshCw size={14} aria-hidden="true" />
            <span>Reset Filters</span>
          </Button>
        </>
      }
    >
      {/* Filters Bar */}
      <section className="vs-card vs-hist__filters">
        <label className="vs-hist__filter-col">
          <span>Date Range</span>
          <select
            className="vs-select"
            value={dateFilter}
            onChange={(e) => {
              setDateFilter(e.target.value);
              setPage(1);
            }}
          >
            <option value="all">All Time</option>
            <option value="30d">Last 30 Days</option>
            <option value="7d">Last 7 Days</option>
          </select>
        </label>

        <label className="vs-hist__filter-col">
          <span>Status</span>
          <select
            className="vs-select"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setPage(1);
            }}
          >
            {HISTORY_STATUS_FILTERS.map((s) => (
              <option key={s} value={s}>{s === 'All' ? 'All Statuses' : s}</option>
            ))}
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
            {HISTORY_RISK_FILTERS.map((r) => (
              <option key={r} value={r}>{r === 'All' ? 'All Risk Levels' : r}</option>
            ))}
          </select>
        </label>

        <label className="vs-hist__filter-col">
          <span>Document Type</span>
          <select
            className="vs-select"
            value={docFilter}
            onChange={(e) => {
              setDocFilter(e.target.value);
              setPage(1);
            }}
          >
            {HISTORY_DOC_FILTERS.map((d) => (
              <option key={d} value={d}>{d === 'All' ? 'All Documents' : d}</option>
            ))}
          </select>
        </label>

        <div className="vs-hist__search-col">
          <span>Search</span>
          <SearchBar
            value={query}
            onChange={(val) => {
              setQuery(val);
              setPage(1);
            }}
            placeholder="Search by name, document number, or case ID..."
          />
        </div>
      </section>

      {/* Summary KPIs */}
      <section className="vs-kpi-grid">
        <StatCard label="Total Records" value={cases.length} trend="MySQL screening cases" tone="blue" icon={ScanText} />
        <StatCard label="Completed" value={completedCount} trend="OCR & validation done" tone="green" icon={CheckCircle2} />
        <StatCard label="Pending / Review" value={pendingCount} trend="In pipeline" tone="amber" icon={AlertTriangle} />
        <StatCard label="Failed / High Risk" value={failedCount} trend="Requires attention" tone="danger" icon={Flag} />
      </section>

      {/* Data Table + Pagination */}
      <section className="vs-card vs-hist__table-wrap">
        <DataTable
          columns={columns}
          rows={paginatedRows}
          sortKey={sortKey}
          sortDir={sortDir}
          onSort={handleSort}
        />

        <div className="vs-hist__pagination">
          <span className="vs-hist__count">
            Showing {paginatedRows.length} of {filtered.length} records
          </span>

          <div className="vs-hist__page-controls">
            <label className="vs-hist__rows-select">
              <span>Rows per page</span>
              <select
                className="vs-select"
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setPage(1);
                }}
              >
                <option value={5}>5</option>
                <option value={10}>10</option>
              </select>
            </label>

            <div className="vs-hist__pages">
              <Button
                variant="secondary"
                size="sm"
                disabled={currentPage <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Prev
              </Button>
              {Array.from({ length: totalPages }, (_, idx) => idx + 1).map((pageNum) => (
                <button
                  key={pageNum}
                  type="button"
                  className={`vs-hist__page-pill ${currentPage === pageNum ? 'is-active' : ''}`}
                  onClick={() => setPage(pageNum)}
                >
                  {pageNum}
                </button>
              ))}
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
        </div>
      </section>
    </DashboardLayout>
  );
}
