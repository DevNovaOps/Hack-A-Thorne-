export const DOCUMENT_CATEGORIES = [
  { id: 'Passport', label: 'Passport', icon: 'BookOpen' },
  { id: 'Visa', label: 'Visa', icon: 'Stamp' },
  { id: 'National ID', label: 'National ID', icon: 'CreditCard' },
  { id: 'Aadhaar', label: 'Aadhaar', icon: 'CreditCard' },
  { id: 'Driving Licence', label: 'Driving Licence', icon: 'Car' },
  { id: 'Permit', label: 'Permit', icon: 'FileCheck2' },
];

export const UPLOAD_GUIDELINES = [
  'All four document corners clearly visible',
  'Sharp, readable MRZ and typography',
  'Avoid optical glare and harsh shadows',
  'Use an unaltered JPG, PNG, or PDF capture',
];

export const DOCUMENT_GUIDELINES = {
  Passport: {
    badgeLabel: 'PASSPORT',
    title: 'Passport guidelines',
    tips: [
      'Capture the full bio-data page with all four corners visible',
      'Keep the two-line MRZ code at the bottom sharp and unobstructed',
      'Avoid hologram glare over the portrait and passport number',
      'Use an unaltered JPG, PNG, or PDF scan',
    ],
  },
  Visa: {
    badgeLabel: 'VISA',
    title: 'Visa guidelines',
    tips: [
      'Capture the entire visa sticker or e-Visa page clearly',
      'Ensure visa number, validity dates, and entry stamp are readable',
      'Keep the bottom MRZ strip flat without page curvature',
      'Avoid shadows across passport binding edges',
    ],
  },
  'National ID': {
    badgeLabel: 'NATIONAL ID',
    title: 'National ID guidelines',
    tips: [
      'Keep all four card edges visible against a plain background',
      'Ensure ID number, full name, and date of birth are in sharp focus',
      'Avoid flash glare across laminated surfaces and holograms',
      'Upload an unaltered JPG, PNG, or PDF capture (front page)',
    ],
  },
  Aadhaar: {
    badgeLabel: 'AADHAAR',
    title: 'Aadhaar guidelines',
    tips: [
      'Ensure the full e-Aadhaar or card layout is clearly visible',
      'Keep the 12-digit Aadhaar number, name, DOB, and gender sharp',
      'Avoid glare or blur over the QR code area',
      'Upload an unaltered JPG, PNG, or PDF capture (masked or full)',
    ],
  },
  'Driving Licence': {
    badgeLabel: 'LICENCE',
    title: 'Driving licence guidelines',
    tips: [
      'Frame all four corners of the licence flat and upright',
      'Keep licence number, issue/expiry dates, and vehicle class legible',
      'Minimize light reflection over the photo and embossed seal',
      'Upload a clear, unedited JPG, PNG, or PDF image',
    ],
  },
  Permit: {
    badgeLabel: 'PERMIT',
    title: 'Permit guidelines',
    tips: [
      'Include the entire permit page with header and authorization seal',
      'Ensure permit number, holder name, and validity period are readable',
      'Avoid creases, shadows, or cut-off stamps around the edges',
      'Upload an unaltered JPG, PNG, or PDF document',
    ],
  },
};

export const SCREENING_TYPES = [
  'Identity & Document Screening',
  'Border Checkpoint Secondary Inspection',
  'Visa & Entry Clearance Audit',
];
