import { useMemo, useState } from 'react';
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
import {
  ANALYTICS_DOC_DISTRIBUTION,
  ANALYTICS_KEY_INSIGHTS,
  ANALYTICS_KPIS,
  ANALYTICS_OUTCOMES,
  ANALYTICS_TOP_ISSUES,
  ANALYTICS_TREND_SERIES,
} from '../../data/mockAnalytics';
import { TOP_RISK_INDICATORS } from '../../data/mockDashboard';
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
  const [docType, setDocType] = useState('All');

  const factor = useMemo(() => {
    const docScale = docType === 'All' ? 1 : docType === 'Passport' ? 0.74 : 0.25;
    const rangeScale = range === '7d' ? 0.36 : 1;
    return docScale * rangeScale;
  }, [docType, range]);

  const trendData = useMemo(() => {
    const baseSeries = ANALYTICS_TREND_SERIES[range] || ANALYTICS_TREND_SERIES['30d'];
    const docScale = docType === 'All' ? 1 : docType === 'Passport' ? 0.74 : 0.25;
    return baseSeries.map((pt) => ({
      ...pt,
      total: Math.round(pt.total * docScale),
      cleared: Math.round(pt.cleared * docScale),
      flagged: Math.round(pt.flagged * docScale),
      highRisk: Math.max(1, Math.round(pt.highRisk * docScale)),
    }));
  }, [range, docType]);

  const scaledKpis = useMemo(() => {
    const baseNumbers = {
      total: 2846,
      cleared: 2548,
      flagged: 211,
      high: 87,
      suspicious: 298,
    };
    return ANALYTICS_KPIS.map((kpi) => ({
      ...kpi,
      value: Math.max(1, Math.round((baseNumbers[kpi.id] || 0) * factor)).toLocaleString(),
    }));
  }, [factor]);

  const scaledOutcomes = useMemo(() => {
    return ANALYTICS_OUTCOMES.map((o) => ({
      ...o,
      value: Math.max(1, Math.round(o.value * factor)),
    }));
  }, [factor]);

  const totalOutcomes = useMemo(
    () => scaledOutcomes.reduce((acc, item) => acc + item.value, 0),
    [scaledOutcomes]
  );

  const filteredDocDist = useMemo(() => {
    const rangeScale = range === '7d' ? 0.36 : 1;
    return ANALYTICS_DOC_DISTRIBUTION.filter((item) => {
      if (docType === 'All') return true;
      if (docType === 'Passport') return item.name === 'Passport';
      return item.name !== 'Passport';
    }).map((item) => ({
      ...item,
      value: Math.max(1, Math.round(item.value * rangeScale)),
    }));
  }, [docType, range]);

  return (
    <DashboardLayout
      title="Reports &"
      accentTitle="Analytics"
      subtitle="Screening trends, performance metrics, risk breakdowns, and suspicious document statistics."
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
          <select
            className="vs-select"
            value={docType}
            onChange={(e) => setDocType(e.target.value)}
            aria-label="Document type filter"
          >
            <option value="All">Document Type: All</option>
            <option value="Passport">Passport</option>
            <option value="ID Card">ID Card / Visa</option>
          </select>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => exportCsv(trendData, `verishield-analytics-${range}.csv`)}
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

      {/* 5 KPI Cards */}
      <section className="vs-analytics__kpis">
        {scaledKpis.map((kpi) => (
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
              <h2>Screening Trends ({docType})</h2>
              <span className="vs-demo-pill">Simulated Analytics</span>
            </div>
            <ResponsiveContainer width="100%" height={240}>
              <AreaChart data={trendData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                <defs>
                  <linearGradient id="anBlue" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#2589FF" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#2589FF" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                <XAxis dataKey="date" tick={{ fill: 'var(--secondary-text)', fontSize: 11 }} />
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
                <Legend />
                <Area type="monotone" dataKey="total" name="Total Screenings" stroke="#2589FF" strokeWidth={2.4} fill="url(#anBlue)" />
                <Area type="monotone" dataKey="cleared" name="Cleared" stroke="#22C985" strokeWidth={2} fill="none" />
                <Area type="monotone" dataKey="flagged" name="Flagged" stroke="#FFB020" strokeWidth={2} fill="none" />
                <Area type="monotone" dataKey="highRisk" name="High Risk" stroke="#FF4D5E" strokeWidth={2} fill="none" />
              </AreaChart>
            </ResponsiveContainer>
          </section>
        )}

        {(activeTab === 'overview' || activeTab === 'risk') && (
          <section className="vs-card vs-card--glow-purple vs-analytics__card">
            <h2>Screening Outcomes</h2>
            <div className="vs-donut-wrap">
              <div className="vs-donut">
                <ResponsiveContainer width="100%" height={184}>
                  <PieChart>
                    <Pie data={scaledOutcomes} dataKey="value" nameKey="name" innerRadius={54} outerRadius={76} paddingAngle={3}>
                      {scaledOutcomes.map((entry) => (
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
                  <strong>{totalOutcomes.toLocaleString()}</strong>
                  <span>Total</span>
                </div>
              </div>
              <ul className="vs-donut-legend">
                {scaledOutcomes.map((o) => (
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
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={filteredDocDist} margin={{ top: 10, right: 10, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border-subtle)" />
                <XAxis dataKey="name" tick={{ fill: 'var(--secondary-text)', fontSize: 11 }} />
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
                <Bar dataKey="value" name="Documents" radius={[6, 6, 0, 0]}>
                  {filteredDocDist.map((entry) => (
                    <Cell key={entry.name} fill={entry.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </section>
        )}

        {(activeTab === 'overview' || activeTab === 'risk') && (
          <section className="vs-card vs-card--glow-blue vs-analytics__card">
            <h2>Suspicious Document Statistics</h2>
            <div className="vs-bars">
              {TOP_RISK_INDICATORS.map((item, idx) => (
                <div key={item.label} className="vs-indicator-row">
                  <div className="vs-indicator-meta">
                    <span>{item.label}</span>
                    <strong>{Math.max(1, Math.round(item.count * factor))} ({item.percent})</strong>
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
              ))}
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
                    <th>Cases</th>
                    <th>% of Total</th>
                  </tr>
                </thead>
                <tbody>
                  {ANALYTICS_TOP_ISSUES.map((row) => (
                    <tr key={row.rank}>
                      <td>{row.rank}</td>
                      <td><strong>{row.issue}</strong></td>
                      <td>{Math.max(1, Math.round(row.cases * factor))}</td>
                      <td>{row.share}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        )}

        <section className="vs-card vs-analytics__card vs-analytics__card--wide">
          <h2>Key Insights</h2>
          <div className="vs-analytics__insights-grid">
            {ANALYTICS_KEY_INSIGHTS.map((text) => (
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
