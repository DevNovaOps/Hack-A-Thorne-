import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Flag,
  LayoutDashboard,
  Plus,
  ScanText,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import StatCard from '../../common/components/StatCard/StatCard';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import SearchBar from '../../common/components/SearchBar/SearchBar';
import DataTable from '../../common/components/DataTable/DataTable';
import Button from '../../common/components/Button/Button';
import {
  DASHBOARD_KPIS,
  DOCUMENT_TYPES_SUMMARY,
  RISK_DISTRIBUTION_DATA,
  SCREENING_ACTIVITY_BY_RANGE,
  TOP_RISK_INDICATORS,
} from '../../data/mockDashboard';
import { useScreening } from '../../hooks/useScreening';
import { DASHBOARD_RANGE_OPTIONS } from './Dashboard.js';
import './Dashboard.css';

const KPI_ICONS = {
  ScanText,
  CheckCircle2,
  AlertTriangle,
  Flag,
};

export default function Dashboard() {
  const navigate = useNavigate();
  const { cases } = useScreening();
  const [range, setRange] = useState('7d');
  const [searchQuery, setSearchQuery] = useState('');
  const [riskFilter, setRiskFilter] = useState('All');

  const activityData = SCREENING_ACTIVITY_BY_RANGE[range] || SCREENING_ACTIVITY_BY_RANGE['7d'];

  const filteredCases = useMemo(() => {
    return cases.filter((c) => {
      const matchesRisk = riskFilter === 'All' || c.riskLevel === riskFilter;
      const q = searchQuery.trim().toLowerCase();
      const matchesQuery =
        !q ||
        String(c.id || '').toLowerCase().includes(q) ||
        String(c.shortId || '').toLowerCase().includes(q) ||
        String(c.subjectName || '').toLowerCase().includes(q) ||
        String(c.documentType || '').toLowerCase().includes(q);
      return matchesRisk && matchesQuery;
    });
  }, [cases, riskFilter, searchQuery]);

  const columns = [
    {
      key: 'id',
      label: 'Case ID',
      render: (row) => (
        <Link to={`/cases/${row.id}`} className="vs-case-link">
          {row.shortId || row.id}
        </Link>
      ),
    },
    { key: 'subjectName', label: 'Subject' },
    { key: 'documentType', label: 'Document Type' },
    { key: 'screenedAt', label: 'Screened At' },
    {
      key: 'riskLevel',
      label: 'Risk Signal',
      render: (row) => <RiskBadge level={row.riskLevel} />,
    },
    {
      key: 'status',
      label: 'Status',
      render: (row) => <RiskBadge level={row.status} />,
    },
    {
      key: 'action',
      label: 'Action',
      render: (row) => (
        <Link to={`/cases/${row.id}`} className="vs-table-link">
          <span>View case</span>
          <ArrowRight size={13} aria-hidden="true" />
        </Link>
      ),
    },
  ];

  return (
    <DashboardLayout
      title="Officer"
      accentTitle="Dashboard"
      subtitle="Review border screening activity, risk distribution, and open investigation cases."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Dashboard' },
      ]}
      bannerIcon={LayoutDashboard}
      headerActions={
        <>
          <select
            className="vs-select"
            value={range}
            onChange={(e) => setRange(e.target.value)}
            aria-label="Select date range"
          >
            {DASHBOARD_RANGE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
          <span className="vs-demo-pill">Demo data</span>
          <Button variant="primary" onClick={() => navigate('/screening/new')}>
            <Plus size={16} aria-hidden="true" />
            <span>New Screening</span>
          </Button>
        </>
      }
    >
      {/* 4 KPI Stat Cards */}
      <section className="vs-kpi-grid" aria-label="Key Metrics">
        {DASHBOARD_KPIS.map((kpi) => (
          <StatCard
            key={kpi.id}
            label={kpi.label}
            value={kpi.displayValue}
            trend={kpi.trend}
            tone={kpi.tone}
            icon={KPI_ICONS[kpi.icon]}
          />
        ))}
      </section>

      {/* 3 Charts Grid */}
      <section className="vs-dash__charts-grid">
        <div className="vs-card vs-card--glow-blue vs-dash__chart-card vs-dash__chart-card--wide">
          <div className="vs-card-head">
            <h2 className="vs-dash__section-title">Screening activity</h2>
            <div className="vs-dash__legend">
              <span><i className="blue" /> Screened</span>
              <span><i className="amber" /> Flagged</span>
            </div>
          </div>

          <div className="vs-dash__chart-box">
            <ResponsiveContainer width="100%" height={220}>
              <AreaChart data={activityData} margin={{ top: 10, right: 12, left: -18, bottom: 0 }}>
                <defs>
                  <linearGradient id="dashAreaBlue" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#00D9FF" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#2589FF" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                <XAxis dataKey="day" tick={{ fill: 'var(--secondary-text)', fontSize: 11 }} />
                <YAxis tick={{ fill: 'var(--secondary-text)', fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: 'var(--card-background)',
                    borderColor: 'var(--border-color)',
                    borderRadius: '10px',
                    color: 'var(--primary-text)',
                  }}
                  itemStyle={{ color: 'var(--primary-text)' }}
                />
                <Area
                  type="monotone"
                  dataKey="screened"
                  name="Screened"
                  stroke="#00D9FF"
                  strokeWidth={2.5}
                  fill="url(#dashAreaBlue)"
                />
                <Area
                  type="monotone"
                  dataKey="flagged"
                  name="Flagged"
                  stroke="#FFB020"
                  strokeWidth={2}
                  fill="none"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Risk Distribution Donut */}
        <div className="vs-card vs-card--glow-purple vs-dash__chart-card">
          <div className="vs-card-head">
            <h2 className="vs-dash__section-title">Risk distribution</h2>
          </div>

          <div className="vs-donut-wrap">
            <div className="vs-donut">
              <ResponsiveContainer width="100%" height={184}>
                <PieChart>
                  <Pie
                    data={RISK_DISTRIBUTION_DATA}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={54}
                    outerRadius={76}
                    paddingAngle={3}
                  >
                    {RISK_DISTRIBUTION_DATA.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--card-background)',
                      borderColor: 'var(--border-color)',
                      borderRadius: '10px',
                      color: 'var(--primary-text)',
                    }}
                    itemStyle={{ color: 'var(--primary-text)' }}
                  />
                </PieChart>
              </ResponsiveContainer>
              <div className="vs-donut-center">
                <strong>1,284</strong>
                <span>Documents</span>
              </div>
            </div>

            <ul className="vs-donut-legend">
              {RISK_DISTRIBUTION_DATA.map((r) => (
                <li key={r.name}>
                  <span>
                    <i style={{ background: r.color }} />
                    {r.name}
                  </span>
                  <strong>{r.percent}%</strong>
                </li>
              ))}
            </ul>
          </div>
        </div>

        {/* Document Types */}
        <div className="vs-card vs-card--glow-blue vs-dash__chart-card">
          <div className="vs-card-head">
            <h2 className="vs-dash__section-title">Document types</h2>
          </div>

          <div className="vs-bars">
            {DOCUMENT_TYPES_SUMMARY.map((item) => (
              <div key={item.type} className="vs-bar-row">
                <span className="lbl">{item.type}</span>
                <div className="track">
                  <div
                    style={{
                      width: `${Math.round((item.count / item.max) * 100)}%`,
                      background: `linear-gradient(90deg, ${item.color}, #2589FF)`,
                    }}
                  />
                </div>
                <strong className="cnt">{item.count}</strong>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Bottom Row: Recent Screenings Table + Top Risk Indicators */}
      <section className="vs-dash__bottom-grid">
        <div className="vs-card vs-dash__table-card">
          <div className="vs-dash__table-head">
            <h2 className="vs-dash__section-title">Recent screenings</h2>

            <div className="vs-dash__table-controls">
              <div className="vs-dash__search">
                <SearchBar
                  value={searchQuery}
                  onChange={setSearchQuery}
                  placeholder="Search by case ID or name..."
                />
              </div>
              <select
                className="vs-select"
                value={riskFilter}
                onChange={(e) => setRiskFilter(e.target.value)}
                aria-label="Filter risk level"
              >
                <option value="All">All risk levels</option>
                <option value="Low">Low Risk</option>
                <option value="Medium">Medium Risk</option>
                <option value="High">High Risk</option>
              </select>
              <Link to="/history" className="vs-table-link">
                <span>View history</span>
                <ArrowRight size={14} aria-hidden="true" />
              </Link>
            </div>
          </div>

          <DataTable columns={columns} rows={filteredCases.slice(0, 5)} />
        </div>

        <div className="vs-card vs-dash__indicators-card">
          <div className="vs-card-head">
            <h2 className="vs-dash__section-title">Top risk indicators</h2>
          </div>

          <div className="vs-bars">
            {TOP_RISK_INDICATORS.map((ind) => (
              <div key={ind.label} className="vs-indicator-row">
                <div className="vs-indicator-meta">
                  <span>{ind.label}</span>
                  <strong>
                    {ind.count} ({ind.percent})
                  </strong>
                </div>
                <div className="track">
                  <div style={{ width: `${ind.ratio}%`, background: '#8B5CF6' }} />
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>
    </DashboardLayout>
  );
}
