export const DASHBOARD_KPIS = [
  {
    id: 'total',
    label: 'Documents Screened',
    value: 1284,
    displayValue: '1,284',
    trend: '+18.7% vs previous period',
    tone: 'blue',
    icon: 'ScanText',
  },
  {
    id: 'verified',
    label: 'Verified Documents',
    value: 1026,
    displayValue: '1,026',
    trend: '79.9% cleared rate',
    tone: 'green',
    icon: 'CheckCircle2',
  },
  {
    id: 'suspicious',
    label: 'Suspicious Documents',
    value: 190,
    displayValue: '190',
    trend: '14.8% flagged for review',
    tone: 'amber',
    icon: 'AlertTriangle',
  },
  {
    id: 'high-risk',
    label: 'High-Risk Cases',
    value: 68,
    displayValue: '68',
    trend: '5.3% escalated alerts',
    tone: 'danger',
    icon: 'Flag',
  },
];

export const SCREENING_ACTIVITY_BY_RANGE = {
  '7d': [
    { day: '15 Jan', screened: 162, flagged: 28, highRisk: 9 },
    { day: '16 Jan', screened: 176, flagged: 35, highRisk: 11 },
    { day: '17 Jan', screened: 188, flagged: 32, highRisk: 8 },
    { day: '18 Jan', screened: 201, flagged: 40, highRisk: 13 },
    { day: '19 Jan', screened: 196, flagged: 38, highRisk: 10 },
    { day: '20 Jan', screened: 218, flagged: 47, highRisk: 12 },
    { day: '21 Jan', screened: 143, flagged: 38, highRisk: 5 },
  ],
  '30d': [
    { day: '28 Dec', screened: 145, flagged: 22, highRisk: 7 },
    { day: '02 Jan', screened: 172, flagged: 29, highRisk: 9 },
    { day: '07 Jan', screened: 184, flagged: 31, highRisk: 11 },
    { day: '12 Jan', screened: 210, flagged: 36, highRisk: 12 },
    { day: '17 Jan', screened: 198, flagged: 33, highRisk: 10 },
    { day: '22 Jan', screened: 224, flagged: 44, highRisk: 14 },
    { day: '26 Jan', screened: 248, flagged: 39, highRisk: 9 },
  ],
};

export const RISK_DISTRIBUTION_DATA = [
  { name: 'Low Risk', value: 1026, percent: 80, color: '#22C985' },
  { name: 'Medium Risk', value: 190, percent: 15, color: '#FFB020' },
  { name: 'High Risk', value: 68, percent: 5, color: '#FF4D5E' },
];

export const DOCUMENT_TYPES_SUMMARY = [
  { type: 'Passport', count: 520, max: 520, color: '#00D9FF' },
  { type: 'Visa', count: 310, max: 520, color: '#2589FF' },
  { type: 'National ID', count: 260, max: 520, color: '#38BDF8' },
  { type: 'Driving Licence', count: 124, max: 520, color: '#60A5FA' },
  { type: 'Permit', count: 70, max: 520, color: '#818CF8' },
];

export const TOP_RISK_INDICATORS = [
  { label: 'Possible Text Tampering', count: 96, percent: '32.2%', ratio: 76 },
  { label: 'Face Mismatch', count: 66, percent: '22.1%', ratio: 54 },
  { label: 'Metadata Anomaly', count: 48, percent: '16.1%', ratio: 40 },
  { label: 'Data Inconsistency', count: 39, percent: '13.1%', ratio: 32 },
  { label: 'Other Issues', count: 49, percent: '16.5%', ratio: 42 },
];
