import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  BarChart3,
  CheckCircle2,
  Download,
  FileText,
  Flag,
  ScanText,
  Sparkles,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import StatCard from '../../common/components/StatCard/StatCard';
import Button from '../../common/components/Button/Button';
import { fetchReportsAnalytics } from '../../services/analyticsService';
import { exportCsv, triggerPrintPdf } from '../../common/scripts/common';
import { ANALYTICS_TABS } from './Analytics.js';
import './Analytics.css';

const KPI_ICON_MAP = {
  total: ScanText,
  cleared: CheckCircle2,
  flagged: AlertTriangle,
  high: Flag,
  suspicious: Sparkles,
};

const INDICATOR_COLORS = [
  'linear-gradient(90deg, #EC4899, #F43F5E)',
  'linear-gradient(90deg, #FF8A3D, #F59E0B)',
  'linear-gradient(90deg, #FBBF24, #F59E0B)',
  'linear-gradient(90deg, #38BDF8, #2589FF)',
  'linear-gradient(90deg, #A855F7, #6366F1)',
];

export default function Analytics() {
  const [activeTab, setActiveTab] = useState('overview');
  const [range, setRange] = useState('30d');
  const [reports, setReports] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    fetchReportsAnalytics(range)
      .then((data) => {
        if (!cancelled) {
          setReports(data);
          setError('');
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setError(err?.message || 'Unable to load analytics from database.');
        }
      });
    return () => {
      cancelled = true;
    };
  }, [range]);

  const kpis = reports?.kpis || [];
  const trendData = reports?.trends || [];
  const outcomes = reports?.outcomes || [];
  const docDistribution = reports?.docDistribution || [];
  const topIssues = reports?.topIssues || [];
  const insights = reports?.insights || [];
  const totalDocs = reports?.summary?.total_documents ?? 0;

  return (
    <DashboardLayout
      title="Reports &"
      accentTitle="Analytics"
      subtitle="Live MySQL screening trends, validation breakdowns, and document statistics."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Reports & Analytics' },
      ]}
      bannerIcon={BarChart3}
      headerActions={
        <>
          <select
            className="vs-select"
            value={range}
            onChange={(e) => setRange(e.target.value)}
            aria-label="Date range"
          >
            <option value="30d">Last 30 Days</option>
            <option value="7d">Last 7 Days</option>
          </select>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => exportCsv(trendData, 'verishield-analytics.csv')}
            disabled={trendData.length === 0}
          >
            <Download size={14} aria-hidden="true" />
            <span>Export CSV</span>
          </Button>
          <Button variant="primary" size="sm" onClick={triggerPrintPdf}>
            <FileText size={14} aria-hidden="true" />
            <span>Export Report (PDF)</span>
          </Button>
        </>
      }
    >
      {error && (
        <div className="vs-auth-alert is-error" role="alert">
          {error}
        </div>
      )}

      {/* Tabs */}
      <nav className="vs-tabs" aria-label="Analytics sections">
        {ANALYTICS_TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            className={`vs-tab ${activeTab === t.id ? 'is-active' : ''}`}
            onClick={() => setActiveTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </nav>

      {/* KPI Cards */}
      <section className="vs-analytics__kpis">
        {kpis.map((kpi) => (
          <StatCard
            key={kpi.id}
            label={kpi.label}
            value={kpi.value}
            trend={kpi.delta}
            tone={kpi.tone}
            icon={KPI_ICON_MAP[kpi.id]}
          />
        ))}
      </section>

      {/* Main Analytics Charts Grid */}
      <div className="vs-analytics__grid">
        {(activeTab === 'overview' || activeTab === 'trends') && (
          <section className="vs-card vs-card--glow-blue vs-analytics__card vs-analytics__card--wide">
            <div className="vs-card-head">
              <h2>Screening Trends</h2>
            </div>
            {trendData.length === 0 ? (
              <p style={{ color: 'var(--secondary-text)', padding: '32px 0', textAlign: 'center' }}>
                No screening trend records in this date window yet.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height={264}>
                <AreaChart data={trendData} margin={{ top: 12, right: 16, left: -16, bottom: 0 }}>
                  <defs>
                    <linearGradient id="anBlue" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#38BDF8" stopOpacity={0.32} />
                      <stop offset="100%" stopColor="#2589FF" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="anGreen" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#22C985" stopOpacity={0.22} />
                      <stop offset="100%" stopColor="#22C985" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="anAmber" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#FFB020" stopOpacity={0.18} />
                      <stop offset="100%" stopColor="#FFB020" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <CartesianGrid strokeDasharray="4 4" vertical={false} stroke="var(--border-subtle)" />
                  <XAxis dataKey="date" axisLine={false} tickLine={false} tick={{ fill: 'var(--secondary-text)', fontSize: 11.5 }} />
                  <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fill: 'var(--secondary-text)', fontSize: 11.5 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--card-background)',
                      borderColor: 'var(--border-color)',
                      borderRadius: '12px',
                      boxShadow: '0 12px 28px rgba(2, 6, 23, 0.35)',
                      color: 'var(--primary-text)',
                    }}
                    itemStyle={{ color: 'var(--primary-text)' }}
                  />
                  <Legend wrapperStyle={{ paddingTop: '10px', fontSize: '0.8rem' }} />
                  <Area type="monotone" dataKey="total" name="Total Screenings" stroke="#38BDF8" strokeWidth={2.5} activeDot={{ r: 5 }} fill="url(#anBlue)" />
                  <Area type="monotone" dataKey="cleared" name="Completed" stroke="#22C985" strokeWidth={2.2} activeDot={{ r: 4.5 }} fill="url(#anGreen)" />
                  <Area type="monotone" dataKey="flagged" name="Pending / Failed" stroke="#FFB020" strokeWidth={2.2} activeDot={{ r: 4.5 }} fill="url(#anAmber)" />
                </AreaChart>
              </ResponsiveContainer>
            )}
          </section>
        )}

        {(activeTab === 'overview' || activeTab === 'risk') && (
          <section className="vs-card vs-card--glow-purple vs-analytics__card">
            <h2>Validation Outcomes</h2>
            <div className="vs-donut-wrap">
              <div className="vs-donut">
                <ResponsiveContainer width="100%" height={184}>
                  <PieChart>
                    <Pie data={outcomes} dataKey="value" nameKey="name" innerRadius={54} outerRadius={76} paddingAngle={3}>
                      {outcomes.map((entry) => (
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
                  <strong>{totalDocs}</strong>
                  <span>Documents</span>
                </div>
              </div>
              <ul className="vs-donut-legend">
                {outcomes.map((o) => (
                  <li key={o.name}>
                    <span><i style={{ background: o.color }} /> {o.name}</span>
                    <strong>{o.value.toLocaleString()} ({o.percent})</strong>
                  </li>
                ))}
              </ul>
            </div>
          </section>
        )}

        {(activeTab === 'overview' || activeTab === 'documents') && (
          <section className="vs-card vs-card--glow-blue vs-analytics__card">
            <h2>Document Type Distribution</h2>
            {docDistribution.length === 0 ? (
              <p style={{ color: 'var(--secondary-text)', padding: '24px 0' }}>
                No uploaded documents recorded yet.
              </p>
            ) : (
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={docDistribution} margin={{ top: 10, right: 10, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="4 4" vertical={false} stroke="var(--border-subtle)" />
                  <XAxis dataKey="name" axisLine={false} tickLine={false} tick={{ fill: 'var(--secondary-text)', fontSize: 11 }} />
                  <YAxis allowDecimals={false} axisLine={false} tickLine={false} tick={{ fill: 'var(--secondary-text)', fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: 'var(--card-background)',
                      borderColor: 'var(--border-color)',
                      borderRadius: '12px',
                      boxShadow: 'var(--card-shadow)',
                      color: 'var(--primary-text)',
                    }}
                    itemStyle={{ color: 'var(--primary-text)' }}
                  />
                  <Bar dataKey="value" name="Documents" radius={[6, 6, 0, 0]}>
                    {docDistribution.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </section>
        )}

        {(activeTab === 'overview' || activeTab === 'risk') && (
          <section className="vs-card vs-card--glow-blue vs-analytics__card">
            <h2>Validation Inconsistencies</h2>
            <div className="vs-bars">
              {topIssues.length === 0 ? (
                <p style={{ color: 'var(--secondary-text)', padding: '16px 0' }}>
                  No validation findings recorded yet.
                </p>
              ) : (
                topIssues.map((item, idx) => (
                  <div key={item.label} className="vs-indicator-row">
                    <div className="vs-indicator-meta">
                      <span>{item.label}</span>
                      <strong>{item.count} ({item.percent})</strong>
                    </div>
                    <div className="track">
                      <div
                        style={{
                          width: `${item.ratio}%`,
                          background: INDICATOR_COLORS[idx % INDICATOR_COLORS.length],
                        }}
                      />
                    </div>
                  </div>
                ))
              )}
            </div>
          </section>
        )}

        {(activeTab === 'overview' || activeTab === 'documents') && (
          <section className="vs-card vs-card--glow-blue vs-analytics__card">
            <h2>Top Document Issues</h2>
            <div className="vs-table-wrap">
              <table className="vs-table">
                <thead>
                  <tr>
                    <th>#</th>
                    <th>Issue Type</th>
                    <th>Count</th>
                    <th>Share</th>
                  </tr>
                </thead>
                <tbody>
                  {topIssues.length === 0 ? (
                    <tr>
                      <td colSpan={4} style={{ textAlign: 'center', color: 'var(--secondary-text)' }}>
                        No validation issues recorded yet.
                      </td>
                    </tr>
                  ) : (
                    topIssues.map((row) => (
                      <tr key={row.rank}>
                        <td>{row.rank}</td>
                        <td><strong>{row.issue}</strong></td>
                        <td>{row.cases}</td>
                        <td>{row.share}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </section>
        )}

        <section className="vs-card vs-analytics__card vs-analytics__card--wide">
          <h2>Database Insights</h2>
          <div className="vs-analytics__insights-grid">
            {insights.map((text) => (
              <div key={text} className="vs-analytics__insight-pill">
                <CheckCircle2 size={16} aria-hidden="true" />
                <span>{text}</span>
              </div>
            ))}
          </div>
        </section>
      </div>
    </DashboardLayout>
  );
}
