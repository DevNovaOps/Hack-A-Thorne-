export const PLATFORM_FEATURES = [
  {
    id: 'ocr',
    kind: 'ocr',
    title: 'OCR Extraction',
    description:
      'Accurately extract key information from passports, visas, IDs and other travel documents.',
    route: '/screening/ocr',
  },
  {
    id: 'validation',
    kind: 'validation',
    title: 'Document Validation',
    description:
      'Verify document format, expiry, mandatory fields and data consistency with AI.',
    route: '/screening/validation',
  },
  {
    id: 'tampering',
    kind: 'tampering',
    title: 'Tampering Detection',
    description:
      'Detect photo, text and stamp manipulation using advanced forensic analysis.',
    route: '/screening/tampering',
  },
  {
    id: 'face',
    kind: 'face',
    title: 'Face Verification',
    description:
      'Compare the document photo with the presented person for accurate identity matching.',
    route: '/screening/face-verification',
  },
  {
    id: 'risk',
    kind: 'risk',
    title: 'Risk Assessment',
    description:
      'Calculate an overall risk score based on document, identity and watchlist checks.',
    route: '/screening/risk-assessment',
  },
  {
    id: 'report',
    kind: 'report',
    title: 'Screening Report',
    description:
      'Generate a complete, verifiable screening report with results and officer decision.',
    route: '/screening/report',
  },
  {
    id: 'history',
    kind: 'history',
    title: 'Screening History',
    description:
      'Access and filter previous screening records, decisions and case outcomes.',
    route: '/history',
  },
  {
    id: 'analytics',
    kind: 'analytics',
    title: 'Reports & Analytics',
    description:
      'Monitor screening trends, document statistics and suspicious activity insights.',
    route: '/analytics',
  },
];
