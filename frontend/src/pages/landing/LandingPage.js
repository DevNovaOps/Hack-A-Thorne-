export const LANDING_FEATURES = [
  {
    id: 'ocr',
    title: 'OCR Extraction',
    description: 'Extract key information from identity documents (e.g., passport, visa, ID).',
    tone: 'cyan',
    icon: 'ScanText',
  },
  {
    id: 'validation',
    title: 'Document Validation',
    description: 'Verify document details against official standards and business rules.',
    tone: 'amber',
    icon: 'ClipboardCheck',
  },
  {
    id: 'tampering',
    title: 'Tampering Detection',
    description: 'Detect signs of manipulation, forgery, or data alteration in documents and images.',
    tone: 'purple',
    icon: 'SearchCheck',
  },
  {
    id: 'face',
    title: 'Face Verification',
    description: 'Match the document holder with the presented individual.',
    tone: 'emerald',
    icon: 'UserCheck',
  },
];

export const LANDING_WORKFLOW_STEPS = [
  { step: '01', title: 'Document Ingestion', detail: 'Upload Passport, Visa, National ID, Driving Licence or Permit.' },
  { step: '02', title: 'Visual Inspection', detail: 'Zoom, rotate, crop and check resolution & optical glare.' },
  { step: '03', title: 'AI OCR & Rules', detail: 'Extract MRZ/fields with per-field confidence and ICAO validation.' },
  { step: '04', title: 'Forensic & Biometrics', detail: 'Run pixel tampering heatmap, 68-point facial match, and risk score.' },
  { step: '05', title: 'Officer Review & Audit', detail: 'Record Approve / Flag / Reject decisions and export PDF/JSON reports.' },
];

export const LANDING_PLATFORM_MODULES = [
  { title: 'Officer Command Dashboard', route: '/dashboard', desc: 'Real-time KPI metrics, screening activity trends, and active case queue.' },
  { title: '8-Step AI Screening Pipeline', route: '/screening/new', desc: 'Separate dedicated pages from upload and preview through OCR, tampering, face match, risk, and report.' },
  { title: 'Screening History & Case Files', route: '/history', desc: 'Filterable audit logs, evidence gallery, officer notes, and case timeline.' },
  { title: 'Reports & Risk Analytics', route: '/analytics', desc: 'Interactive Recharts breakdowns of risk signals and document anomalies.' },
];
