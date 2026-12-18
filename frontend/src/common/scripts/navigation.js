export const PUBLIC_NAV_LINKS = [
  { label: 'Home', path: '/' },
  { label: 'Features', path: '/features' },
  { label: 'How It Works', path: '/how-it-works' },
  {
    label: 'Modules',
    path: '/modules',
    children: [
      { label: 'All Screening Modules', path: '/modules', isPublic: true },
      { label: 'Upload Document', path: '/screening/new' },
      { label: 'Document Preview', path: '/screening/preview' },
      { label: 'OCR Extraction', path: '/screening/ocr' },
      { label: 'Document Validation', path: '/screening/validation' },
      { label: 'Tampering Detection', path: '/screening/tampering' },
      { label: 'Face Verification', path: '/screening/face-verification' },
      { label: 'Risk Assessment', path: '/screening/risk-assessment' },
      { label: 'Screening Report', path: '/screening/report' },
      { label: 'Screening History', path: '/history' },
      { label: 'Watchlist', path: '/watchlist' },
      { label: 'Reports & Analytics', path: '/analytics' },
    ],
  },
  { label: 'About', path: '/#about' },
];

export const SIDEBAR_WORKSPACE_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', path: '/dashboard', icon: 'Home' },
  { id: 'history', label: 'Screening History', path: '/history', icon: 'History' },
  { id: 'cases', label: 'Cases', path: '/cases/CS-2025-0142', matchPrefix: '/cases', icon: 'FolderSearch' },
  { id: 'analytics', label: 'Reports & Analytics', path: '/analytics', icon: 'BarChart3' },
  { id: 'watchlist', label: 'Watchlist', path: '/watchlist', icon: 'ShieldAlert' },
  { id: 'settings', label: 'Settings', path: '/profile', icon: 'Settings' },
];

export const SIDEBAR_SCREENING_MODULES = [
  { id: 'upload', label: '1. Upload Document', path: '/screening/new', icon: 'ScanLine' },
  { id: 'preview', label: '2. Document Preview', path: '/screening/preview', icon: 'FileSearch' },
  { id: 'ocr', label: '3. OCR Extraction', path: '/screening/ocr', icon: 'ScanText' },
  { id: 'validation', label: '4. Document Validation', path: '/screening/validation', icon: 'ShieldCheck' },
  { id: 'tampering', label: '5. Tampering Detection', path: '/screening/tampering', icon: 'Layers' },
  { id: 'face', label: '6. Face Verification', path: '/screening/face-verification', icon: 'UserCheck' },
  { id: 'risk', label: '7. Risk Assessment', path: '/screening/risk-assessment', icon: 'AlertTriangle' },
  { id: 'report', label: '8. Screening Report', path: '/screening/report', icon: 'ClipboardCheck' },
];
