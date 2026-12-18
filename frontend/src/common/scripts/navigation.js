export const PUBLIC_NAV_LINKS = [
  { label: 'Home', path: '/' },
  { label: 'Features', path: '/features' },
  { label: 'How It Works', path: '/how-it-works' },
  {
    label: 'Modules',
    path: '/modules',
    children: [
      { label: 'All Screening Modules', path: '/modules', isPublic: true },
      { label: 'OCR Extraction', path: '/screening/ocr' },
      { label: 'Document Validation', path: '/screening/validation' },
      { label: 'Tampering Detection', path: '/screening/tampering' },
      { label: 'Face Verification', path: '/screening/face-verification' },
      { label: 'Risk Assessment', path: '/screening/risk-assessment' },
      { label: 'Screening Report', path: '/screening/report' },
      { label: 'Screening History', path: '/history' },
      { label: 'Reports & Analytics', path: '/analytics' },
    ],
  },
  { label: 'About', path: '/#about' },
];

export const SIDEBAR_NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', path: '/dashboard', icon: 'Home' },
  { id: 'new-screening', label: 'New Screening', path: '/screening/new', icon: 'ScanLine' },
  { id: 'history', label: 'Screening History', path: '/history', icon: 'History' },
  { id: 'cases', label: 'Cases', path: '/cases/CS-2025-0142', matchPrefix: '/cases', icon: 'FolderSearch' },
  { id: 'analytics', label: 'Reports & Analytics', path: '/analytics', icon: 'BarChart3' },
  { id: 'watchlist', label: 'Watchlist', action: 'watchlist', icon: 'ShieldAlert' },
  { id: 'settings', label: 'Settings', path: '/profile', icon: 'Settings' },
];

export const SCREENING_SUB_TABS = [
  { id: 'ocr', label: 'OCR Results', path: '/screening/ocr', icon: 'ScanText' },
  { id: 'validation', label: 'Document Validation', path: '/screening/validation', icon: 'ShieldCheck' },
  { id: 'tampering', label: 'Tampering Detection', path: '/screening/tampering', icon: 'Layers' },
  { id: 'face', label: 'Face Verification', path: '/screening/face-verification', icon: 'UserCheck' },
  { id: 'risk', label: 'Risk Assessment', path: '/screening/risk-assessment', icon: 'AlertTriangle' },
];
