import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Download,
  FileText,
  Layers,
  ShieldCheck,
} from 'lucide-react';
import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import ScreeningStepper from '../../common/components/ScreeningStepper/ScreeningStepper';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import { useScreening } from '../../hooks/useScreening';
import { downloadJson, triggerPrintPdf } from '../../common/scripts/common';
import { RISK_RANGES } from './RiskAssessment.js';
import './RiskAssessment.css';

export default function RiskAssessment() {
  const navigate = useNavigate();
  const { workflowData } = useScreening();
  const risk = workflowData.riskAssessment;

  const pieData = risk.factors.map((f) => ({
    name: f.name,
    value: Math.max(f.score, 2),
    actualScore: f.score,
    color: f.color,
  }));

  const isLow = risk.level === 'Low';
  const angleRad = Math.PI * (1 - Math.min(100, Math.max(0, risk.overallScore)) / 100);
  const dotX = 100 + 76 * Math.cos(angleRad);
  const dotY = 104 - 76 * Math.sin(angleRad);

  return (
    <DashboardLayout
      title="Risk"
      accentTitle="Assessment"
      subtitle="Combined multi-module risk score, factor weights, and officer recommendations."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Screening', path: '/screening/new' },
        { label: 'Risk Assessment' },
      ]}
      bannerIcon={AlertTriangle}
      headerActions={
        <>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => downloadJson(risk, `${workflowData.caseId}-risk.json`)}
          >
            <Download size={14} aria-hidden="true" />
            <span>Export JSON</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={triggerPrintPdf}>
            <FileText size={14} aria-hidden="true" />
            <span>Download Report</span>
          </Button>
        </>
      }
    >
      <ScreeningStepper currentStep={3} showSubTabs />

      <div className="vs-risk__grid">
        {/* Overall Risk Gauge */}
        <section className="vs-card vs-card--glow-blue vs-risk__gauge-card">
          <div className="vs-card-head">
            <div className="vs-card-head__title">
              <ShieldCheck size={18} aria-hidden="true" />
              <h2>Overall risk score</h2>
            </div>
            <RiskBadge level={risk.level} label={`${risk.level} Risk`} />
          </div>

          <div className="vs-risk__gauge-wrap">
            <svg viewBox="0 0 200 120" className="vs-risk__arc" aria-label={`Overall risk score ${risk.overallScore} out of 100`}>
              <defs>
                <linearGradient id="riskArcGrad" x1="0%" y1="0%" x2="100%" y2="0%">
                  <stop offset="0%" stopColor="#22C985" />
                  <stop offset="50%" stopColor="#FFB020" />
                  <stop offset="100%" stopColor="#FF4D5E" />
                </linearGradient>
              </defs>
              <path
                d="M24 104 A76 76 0 0 1 176 104"
                fill="none"
                stroke="var(--border-subtle)"
                strokeWidth="14"
                strokeLinecap="round"
              />
              <path
                d="M24 104 A76 76 0 0 1 176 104"
                fill="none"
                stroke="url(#riskArcGrad)"
                strokeWidth="14"
                strokeLinecap="round"
              />
              <circle
                cx={dotX}
                cy={dotY}
                r="7.5"
                fill="#FFFFFF"
                stroke={isLow ? '#22C985' : '#FFB020'}
                strokeWidth="3.5"
              />
            </svg>
            <div className="vs-risk__score-center">
              <strong>
                {risk.overallScore}
                <span>/100</span>
              </strong>
              <small>{risk.level} • Demo</small>
            </div>
          </div>

          <div className="vs-risk__legend">
            {RISK_RANGES.map((item) => (
              <div key={item.label} className="vs-risk__legend-item">
                <span>
                  <i style={{ background: item.color }} />
                  <strong>{item.label}</strong>
                </span>
                <small>{item.range}</small>
              </div>
            ))}
          </div>

          <p className="vs-risk__disclaimer">
            Illustrative document-risk score generated from demo screening checks, not an automated final decision.
          </p>
        </section>

        {/* Risk Breakdown Factors */}
        <section className="vs-card vs-card--glow-purple vs-risk__factors-card">
          <div className="vs-card-head__title">
            <Layers size={18} aria-hidden="true" />
            <h2>Module contributions &amp; risk breakdown</h2>
          </div>

          <div className="vs-risk__factors-list">
            {risk.factors.map((factor) => (
              <div key={factor.name} className="vs-risk__factor-row">
                <div className="vs-risk__factor-head">
                  <strong>{factor.name}</strong>
                  <div className="vs-risk__factor-meta">
                    <span>{factor.score} / 100</span>
                    <RiskBadge level={factor.level} />
                  </div>
                </div>
                <div className="vs-risk__factor-bar">
                  <div
                    style={{
                      width: `${Math.max(4, factor.score)}%`,
                      background: factor.color,
                    }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Recharts Risk Distribution Donut */}
        <section className="vs-card vs-risk__dist-card">
          <div className="vs-card-head__title">
            <h2>Risk distribution</h2>
          </div>
          <div className="vs-risk__chart-row">
            <div className="vs-risk__donut">
              <ResponsiveContainer width="100%" height={200}>
                <PieChart>
                  <Pie
                    data={pieData}
                    dataKey="value"
                    nameKey="name"
                    innerRadius={56}
                    outerRadius={80}
                    paddingAngle={3}
                  >
                    {pieData.map((entry) => (
                      <Cell key={entry.name} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip
                    formatter={(val, name, props) => [`${props.payload.actualScore} pts`, name]}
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
              <div className="vs-risk__donut-label">
                <strong>{risk.overallScore}/100</strong>
                <span>Overall</span>
              </div>
            </div>

            <ul className="vs-risk__dist-legend">
              {risk.factors.map((f) => (
                <li key={f.name}>
                  <span>
                    <i style={{ background: f.color }} />
                    {f.name}
                  </span>
                  <strong>{f.score}%</strong>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* Recommended Officer Action */}
        <section className="vs-card vs-risk__rec-card">
          <div className="vs-card-head__title">
            <h2>Risk insight &amp; recommended action</h2>
          </div>

          <div className={`vs-status-banner ${isLow ? 'is-ok' : 'is-warn'}`}>
            {isLow ? <CheckCircle2 size={19} /> : <AlertTriangle size={19} />}
            <div>
              <strong>{isLow ? 'Recommendation: Clear / Proceed' : 'Recommendation: Manual Officer Review'}</strong>
              <p>{risk.recommendation}</p>
            </div>
          </div>

          <p className="vs-risk__rec-note">
            Proceed to the final Screening Report to record your official decision and export case PDF/JSON records.
          </p>
        </section>
      </div>

      <div className="vs-workflow-footer">
        <Button variant="secondary" onClick={() => navigate('/screening/face-verification')}>
          <ArrowLeft size={16} aria-hidden="true" />
          <span>Back to Face Verification</span>
        </Button>
        <Button variant="primary" size="lg" onClick={() => navigate('/screening/report')}>
          <span>Review Screening Report</span>
          <ArrowRight size={16} aria-hidden="true" />
        </Button>
      </div>
    </DashboardLayout>
  );
}
