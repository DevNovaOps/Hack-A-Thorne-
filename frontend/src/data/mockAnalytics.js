export const ANALYTICS_KPIS = [
  { id: 'total', label: 'Total Screenings', value: '2,846', delta: '+18.7%', tone: 'blue' },
  { id: 'cleared', label: 'Cleared', value: '2,548', delta: '+9.5%', tone: 'green' },
  { id: 'flagged', label: 'Flagged (Review)', value: '211', delta: '7.4%', tone: 'amber' },
  { id: 'high', label: 'High Risk', value: '87', delta: '3.1%', tone: 'danger' },
  { id: 'suspicious', label: 'Suspicious Documents', value: '298', delta: '10.5% of total', tone: 'purple' },
];

export const ANALYTICS_TREND_SERIES = {
  '30d': [
    { date: '27 Dec', total: 74, cleared: 58, flagged: 16, highRisk: 5 },
    { date: '31 Dec', total: 96, cleared: 75, flagged: 21, highRisk: 7 },
    { date: '4 Jan', total: 92, cleared: 70, flagged: 22, highRisk: 6 },
    { date: '8 Jan', total: 124, cleared: 97, flagged: 27, highRisk: 8 },
    { date: '12 Jan', total: 141, cleared: 112, flagged: 29, highRisk: 9 },
    { date: '16 Jan', total: 114, cleared: 91, flagged: 23, highRisk: 6 },
    { date: '20 Jan', total: 138, cleared: 109, flagged: 29, highRisk: 7 },
    { date: '24 Jan', total: 152, cleared: 122, flagged: 30, highRisk: 8 },
    { date: '26 Jan', total: 179, cleared: 143, flagged: 36, highRisk: 10 },
  ],
  '7d': [
    { date: '20 Jan', total: 138, cleared: 109, flagged: 29, highRisk: 7 },
    { date: '21 Jan', total: 144, cleared: 116, flagged: 28, highRisk: 6 },
    { date: '22 Jan', total: 150, cleared: 121, flagged: 29, highRisk: 8 },
    { date: '23 Jan', total: 142, cleared: 114, flagged: 28, highRisk: 7 },
    { date: '24 Jan', total: 152, cleared: 122, flagged: 30, highRisk: 8 },
    { date: '25 Jan', total: 164, cleared: 133, flagged: 31, highRisk: 7 },
    { date: '26 Jan', total: 179, cleared: 143, flagged: 36, highRisk: 10 },
  ],
};

export const ANALYTICS_OUTCOMES = [
  { name: 'Cleared', value: 2548, percent: '89.5%', color: '#22C985' },
  { name: 'Flagged (Review)', value: 211, percent: '7.4%', color: '#FFB020' },
  { name: 'High Risk', value: 87, percent: '3.1%', color: '#FF4D5E' },
];

export const ANALYTICS_DOC_DISTRIBUTION = [
  { name: 'Passport', value: 2102, percent: '73.9%', color: '#2589FF' },
  { name: 'ID Card', value: 384, percent: '13.5%', color: '#A855F7' },
  { name: 'Visa', value: 210, percent: '7.4%', color: '#00D9FF' },
  { name: 'Other', value: 150, percent: '5.2%', color: '#64748B' },
];

export const ANALYTICS_TOP_ISSUES = [
  { rank: 1, issue: 'Text Tampering', cases: 96, share: '3.4%' },
  { rank: 2, issue: 'Face Mismatch', cases: 66, share: '2.3%' },
  { rank: 3, issue: 'Metadata Anomaly', cases: 48, share: '1.7%' },
  { rank: 4, issue: 'Data Inconsistency', cases: 39, share: '1.4%' },
  { rank: 5, issue: 'Invalid / Altered Stamp', cases: 28, share: '1.0%' },
];

export const ANALYTICS_KEY_INSIGHTS = [
  'Screenings increased by 18.7% (2,846 vs. 2,398 in prior window).',
  'Suspicious document rate stands at 10.5% overall with 3.1% critical alerts.',
  'Most frequent forensic signal: Text Tampering (32.2% of flagged cases).',
  'Demo benchmark OCR field certainty averages 98.7% across passport captures.',
];
