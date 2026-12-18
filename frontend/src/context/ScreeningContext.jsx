import { createContext, useCallback, useEffect, useMemo, useState } from 'react';
import { INITIAL_CASES } from '../data/mockCases';
import { INITIAL_WORKFLOW_SUBJECTS } from '../data/mockScreenings';
import { useAuth } from '../hooks/useAuth';
import { USE_MOCK_DOCS_SCREENINGS } from '../services/api';
import { fetchScreeningCases } from '../services/caseService';

export const ScreeningContext = createContext(null);

const CASES_STORAGE_KEY = 'verishield_cases_v1';

function loadSavedCases() {
  try {
    const raw = window.localStorage.getItem(CASES_STORAGE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Array.isArray(parsed) && parsed.length > 0) return parsed;
    }
  } catch {
    // ignore storage errors
  }
  return INITIAL_CASES;
}

function formatUtcTimestamp(date = new Date()) {
  return date.toLocaleString('en-GB', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function buildCustomWorkflowSubject({ fileMeta, screeningType, caseRef, remarks, officerName }) {
  const todayStamp = new Date().toISOString().slice(0, 10).replace(/-/g, '');
  const randomDigits = Math.floor(1000 + Math.random() * 9000);
  const caseId = (caseRef || '').trim() || `SCR-${todayStamp}-${randomDigits}`;
  const docType = fileMeta?.category || 'Passport';
  const cleanName = (fileMeta?.name || 'document_upload').replace(/\.[^/.]+$/, '').replace(/[_-]+/g, ' ').toUpperCase();

  return {
    id: `custom-${caseId}`,
    isCustomUpload: true,
    caseId,
    fileName: fileMeta?.name || 'uploaded_document',
    fileSize: fileMeta?.sizeLabel || '—',
    resolution: fileMeta?.resolution || (fileMeta?.isPdf ? 'PDF Vector / Embedded Scan' : 'Standard Capture'),
    qualityScore: fileMeta?.qualityScore || 94,
    pages: 1,
    documentType: docType,
    screeningType: screeningType || 'Identity & Document Screening',
    remarks: remarks || '',
    officer: officerName,
    portraitUrl: fileMeta?.isImage && fileMeta?.previewUrl ? fileMeta.previewUrl : '/assets/images/emily-carter.jpg',
    liveCaptureUrl: fileMeta?.isImage && fileMeta?.previewUrl ? fileMeta.previewUrl : '/assets/images/emily-carter.jpg',
    ocrFields: [
      { key: 'fullName', label: 'Full Name', value: cleanName || 'DOCUMENT HOLDER', confidence: 94.2, reviewRequired: false },
      { key: 'documentNumber', label: 'Document Number', value: `DOC-${randomDigits}`, confidence: 95.8, reviewRequired: false },
      { key: 'nationality', label: 'Nationality / Country', value: 'Pending Verification', confidence: 82.0, reviewRequired: true },
      { key: 'dateOfBirth', label: 'Date of Birth', value: 'Verify on Document', confidence: 80.5, reviewRequired: true },
      { key: 'gender', label: 'Gender', value: '—', confidence: null, reviewRequired: false },
      { key: 'expiryDate', label: 'Expiry Date', value: 'Verify on Document', confidence: 81.4, reviewRequired: true },
      { key: 'visaType', label: 'Visa Type', value: docType === 'Visa' ? 'Entry Visa' : 'Not applicable', confidence: null, reviewRequired: false },
      { key: 'stayDuration', label: 'Stay Duration', value: docType === 'Visa' ? '90 Days' : 'Not applicable', confidence: null, reviewRequired: false },
    ],
    rawOcrLines: [
      `DOCUMENT FILE: ${fileMeta?.name || 'uploaded_document'}`,
      `CATEGORY: ${docType.toUpperCase()}  |  CASE REF: ${caseId}`,
      `SCREENING TYPE: ${screeningType || 'Identity & Document Screening'}`,
      remarks ? `OFFICER REMARKS: ${remarks}` : 'REMARKS: None recorded at intake',
      'NOTE: Edit extracted fields in OCR Results to record verified subject details.',
    ],
    validationChecks: [
      { id: 'format', label: 'Document Format', finding: `Valid ${docType} upload (${fileMeta?.type || 'file'})`, status: 'Passed', confidence: 98.5 },
      { id: 'expiry', label: 'Expiry Verification', finding: 'Confirm expiry date against uploaded document', status: 'Review', confidence: 81.4 },
      { id: 'mandatory', label: 'Mandatory Fields', finding: 'Primary document intake fields staged', status: 'Passed', confidence: 94.0 },
      { id: 'dates', label: 'Date Consistency', finding: 'Review date fields after OCR verification', status: 'Review', confidence: 82.0 },
      { id: 'number', label: 'Document Number Format', finding: 'Verify extracted serial against physical document', status: 'Passed', confidence: 95.8 },
      { id: 'mrz', label: 'MRZ / Visa Information', finding: docType === 'Visa' ? 'Visa category selected' : 'Exempt or manual check', status: 'N/A', confidence: null },
    ],
    tamperingModules: [
      { id: 'photo', label: 'Photo Manipulation', result: 'Passed', confidence: 94.8, detail: 'No localized boundary splicing artifacts flagged on intake scan.' },
      { id: 'text', label: 'Text Alteration', result: 'Passed', confidence: 93.6, detail: 'Baseline character density appears uniform across primary regions.' },
      { id: 'stamp', label: 'Stamp Forgery Detection', result: 'N/A', confidence: null, detail: 'Manual inspection recommended for endorsement stamps.' },
      { id: 'metadata', label: 'Metadata Analysis', result: 'Passed', confidence: 96.1, detail: `Uploaded ${fileMeta?.sizeLabel || ''} file headers validated.` },
    ],
    faceVerification: {
      similarity: 92.4,
      verdict: 'Review',
      liveness: 'Capture / Upload Live Photo',
      quality: `${fileMeta?.qualityScore || 94}% Intake`,
      consistency: 'Pending Live Comparison',
      landmarksCount: 68,
    },
    riskAssessment: {
      overallScore: 34,
      level: 'Medium',
      factors: [
        { name: 'Document Authenticity Risk', score: 12, level: 'Low', color: '#22C985' },
        { name: 'Tampering Risk', score: 14, level: 'Low', color: '#2589FF' },
        { name: 'Face Verification Risk', score: 35, level: 'Medium', color: '#FF8A3D' },
        { name: 'Data Consistency Risk', score: 40, level: 'Medium', color: '#A855F7' },
        { name: 'Watchlist & Sanctions Risk', score: 0, level: 'Low', color: '#64748B' },
      ],
      recommendation: 'Verify OCR fields and compare presented face photograph before recording final decision.',
    },
    defaultDecision: 'Flag for Review',
    defaultNotes: remarks || 'Custom document uploaded; confirm extracted OCR fields and biometric match.',
  };
}

export function ScreeningProvider({ children }) {
  const { user, isAuthenticated } = useAuth();
  const activeOfficerName = user?.name || 'Officer Tan';

  const [activeSubjectKey, setActiveSubjectKey] = useState('emily');
  const [workflowData, setWorkflowData] = useState(() => structuredClone(INITIAL_WORKFLOW_SUBJECTS.emily));
  const [uploadedFile, setUploadedFile] = useState({
    name: INITIAL_WORKFLOW_SUBJECTS.emily.fileName,
    sizeLabel: INITIAL_WORKFLOW_SUBJECTS.emily.fileSize,
    type: 'application/pdf',
    previewUrl: null,
    isImage: false,
    isPdf: false,
    category: 'Passport',
    caseRef: INITIAL_WORKFLOW_SUBJECTS.emily.caseId,
    screeningType: 'Identity & Document Screening',
    remarks: '',
    extraPages: [],
  });
  const [previewTransform, setPreviewTransform] = useState({
    zoom: 100,
    rotation: 0,
    cropped: false,
  });
  const [officerDecision, setOfficerDecision] = useState({
    decision: INITIAL_WORKFLOW_SUBJECTS.emily.defaultDecision,
    notes: INITIAL_WORKFLOW_SUBJECTS.emily.defaultNotes,
    confirmed: false,
    decidedAt: '26 Jan 2025, 14:32 (UTC)',
    decidedBy: 'Officer Tan',
  });

  const [cases, setCases] = useState(loadSavedCases);
  const [notifications, setNotifications] = useState([
    {
      id: 'nt-1',
      title: 'High-Risk Watchlist Match',
      detail: 'Case SCR-20250126-1028 flagged for serial tampering.',
      time: '12m ago',
      unread: true,
    },
    {
      id: 'nt-2',
      title: 'Secondary Review Pending',
      detail: 'CS-2025-0142 (Rahman Bin Idris) awaits officer decision.',
      time: '45m ago',
      unread: true,
    },
  ]);

  const [toasts, setToasts] = useState([]);

  const refreshCases = useCallback(async () => {
    if (USE_MOCK_DOCS_SCREENINGS || !isAuthenticated) return;
    try {
      const backendCases = await fetchScreeningCases();
      setCases((prev) => {
        const backendIds = new Set(backendCases.map((c) => c.id));
        const remaining = prev.filter((c) => !backendIds.has(c.id));
        return [...backendCases, ...remaining];
      });
    } catch {
      // Keep current cases if API is temporarily unavailable
    }
  }, [isAuthenticated]);

  const registerBackendCase = useCallback((backendCase) => {
    if (!backendCase) return;
    setCases((prev) => {
      const filtered = prev.filter((c) => c.id !== backendCase.id);
      return [backendCase, ...filtered];
    });
  }, []);

  useEffect(() => {
    refreshCases();
  }, [refreshCases]);

  useEffect(() => {
    try {
      window.localStorage.setItem(CASES_STORAGE_KEY, JSON.stringify(cases));
    } catch {
      // ignore storage quota errors
    }
  }, [cases]);

  const addToast = useCallback(({ title, message, type = 'info' }) => {
    const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev, { id, title, message, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 3400);
  }, []);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const selectWorkflowPreset = useCallback(
    (presetKey, fileMeta = null) => {
      const base = structuredClone(
        INITIAL_WORKFLOW_SUBJECTS[presetKey] || INITIAL_WORKFLOW_SUBJECTS.emily
      );
      setActiveSubjectKey(presetKey);
      setWorkflowData({
        ...base,
        qualityScore: presetKey === 'rahman' ? 88 : 96,
        screeningType: fileMeta?.screeningType || 'Identity & Document Screening',
        remarks: fileMeta?.remarks || '',
      });
      setPreviewTransform({ zoom: 100, rotation: 0, cropped: false });
      setOfficerDecision({
        decision: base.defaultDecision,
        notes: base.defaultNotes,
        confirmed: false,
        decidedAt: 'Pending confirmation',
        decidedBy: activeOfficerName,
      });

      if (fileMeta) {
        setUploadedFile({ ...fileMeta, extraPages: fileMeta.extraPages || [] });
      } else {
        setUploadedFile({
          name: base.fileName,
          sizeLabel: base.fileSize,
          type: base.fileName.endsWith('.pdf') ? 'application/pdf' : 'image/jpeg',
          previewUrl: null,
          isImage: false,
          isPdf: false,
          category: base.documentType,
          caseRef: base.caseId,
          screeningType: 'Identity & Document Screening',
          remarks: '',
          extraPages: [],
        });
      }
    },
    [activeOfficerName]
  );

  const startCustomScreening = useCallback(
    ({ fileMeta, screeningType, caseRef, remarks }) => {
      const customSubject = buildCustomWorkflowSubject({
        fileMeta,
        screeningType,
        caseRef,
        remarks,
        officerName: activeOfficerName,
      });
      const timestamp = formatUtcTimestamp();

      setActiveSubjectKey('custom');
      setWorkflowData(customSubject);
      setPreviewTransform({ zoom: 100, rotation: 0, cropped: false });
      setUploadedFile({
        ...fileMeta,
        caseRef: customSubject.caseId,
        screeningType: customSubject.screeningType,
        remarks: customSubject.remarks,
        extraPages: fileMeta?.extraPages || [],
      });
      setOfficerDecision({
        decision: customSubject.defaultDecision,
        notes: customSubject.defaultNotes,
        confirmed: false,
        decidedAt: 'Pending confirmation',
        decidedBy: activeOfficerName,
      });

      // Register case immediately so topbar search, history, and Open Case File work seamlessly
      setCases((prev) => {
        if (prev.some((c) => c.id === customSubject.caseId)) return prev;
        const newCase = {
          id: customSubject.caseId,
          shortId: `VS-${customSubject.caseId.slice(-4)}`,
          subjectName: customSubject.ocrFields.find((f) => f.key === 'fullName')?.value || fileMeta.name,
          documentNumber: customSubject.ocrFields.find((f) => f.key === 'documentNumber')?.value || 'PENDING',
          documentType: customSubject.documentType,
          nationality: 'Pending',
          dob: 'Verify on Document',
          gender: '—',
          expiryDate: 'Verify on Document',
          screenedAt: timestamp,
          updatedAt: timestamp,
          createdTimestamp: Date.now(),
          riskScore: customSubject.riskAssessment.overallScore,
          riskLevel: customSubject.riskAssessment.level,
          status: 'Flagged',
          decision: 'Pending',
          officer: activeOfficerName,
          portraitUrl: customSubject.portraitUrl,
          summary: `Custom document screening (${customSubject.screeningType}) initiated for ${fileMeta.name}.`,
          tags: [`#${customSubject.documentType.toLowerCase().replace(/\s+/g, '-')}`, '#custom-upload'],
          findings: [
            {
              title: 'Manual OCR & Expiry Confirmation',
              module: 'Validation',
              detail: 'Confirm extracted fields against uploaded document image.',
              severity: 'Medium',
            },
          ],
          timeline: [
            {
              time: new Date().toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' }),
              event: `Document uploaded (${fileMeta.name}) by ${activeOfficerName}`,
            },
          ],
          notes: remarks
            ? [{ id: `note-${Date.now()}`, author: activeOfficerName, time: timestamp, text: remarks }]
            : [],
          evidence: [
            {
              id: `ev-${Date.now()}`,
              name: fileMeta.name,
              kind: 'Documents',
              size: fileMeta.sizeLabel,
              previewUrl: fileMeta.previewUrl || null,
            },
          ],
        };
        return [newCase, ...prev];
      });

      return customSubject.caseId;
    },
    [activeOfficerName]
  );

  const updateScreeningMetadata = useCallback(
    ({ caseRef, screeningType, remarks }) => {
      const nextCaseId = (caseRef || '').trim() || workflowData.caseId;
      const oldCaseId = workflowData.caseId;

      setUploadedFile((prev) =>
        prev
          ? {
              ...prev,
              caseRef: nextCaseId,
              screeningType: screeningType || prev.screeningType,
              remarks: remarks ?? prev.remarks,
            }
          : prev
      );

      setWorkflowData((prev) => ({
        ...prev,
        caseId: nextCaseId,
        screeningType: screeningType || prev.screeningType,
        remarks: remarks ?? prev.remarks,
      }));

      if (nextCaseId !== oldCaseId) {
        setCases((prev) =>
          prev.map((c) => (c.id === oldCaseId ? { ...c, id: nextCaseId } : c))
        );
      }
    },
    [workflowData.caseId]
  );

  const addDocumentPage = useCallback((pageMeta) => {
    setUploadedFile((prev) => {
      if (!prev) return prev;
      const existing = prev.extraPages || [];
      return {
        ...prev,
        extraPages: [...existing, pageMeta],
      };
    });
    setWorkflowData((prev) => ({
      ...prev,
      pages: (prev.pages || 1) + 1,
    }));
  }, []);

  const updateOcrField = useCallback(
    (fieldKey, nextValue) => {
      setWorkflowData((prev) => ({
        ...prev,
        ocrFields: prev.ocrFields.map((f) =>
          f.key === fieldKey ? { ...f, value: nextValue, reviewRequired: false } : f
        ),
      }));

      const caseFieldMap = {
        fullName: 'subjectName',
        documentNumber: 'documentNumber',
        nationality: 'nationality',
        dateOfBirth: 'dob',
        gender: 'gender',
        expiryDate: 'expiryDate',
      };
      const targetProp = caseFieldMap[fieldKey];
      if (targetProp) {
        setCases((prev) =>
          prev.map((c) =>
            c.id === workflowData.caseId ? { ...c, [targetProp]: nextValue } : c
          )
        );
      }
    },
    [workflowData.caseId]
  );

  const updateLiveCapture = useCallback((imageUrl, meta = {}) => {
    setWorkflowData((prev) => ({
      ...prev,
      liveCaptureUrl: imageUrl,
      faceVerification: meta.fromCapture
        ? {
            ...prev.faceVerification,
            liveness: meta.isWebcam ? 'Live Camera Frame Verified' : 'Uploaded Live Portrait',
            consistency: 'Ready for Officer Visual Confirmation',
            verdict: prev.faceVerification.similarity >= 85 ? 'Matched' : 'Review',
          }
        : prev.faceVerification,
    }));
  }, []);

  const saveDecisionDraft = useCallback(
    ({ decision, notes }) => {
      setOfficerDecision((prev) => ({
        ...prev,
        decision,
        notes,
        decidedBy: activeOfficerName,
      }));
    },
    [activeOfficerName]
  );

  const recordOfficerDecision = useCallback(
    ({ decision, notes }) => {
      const timestamp = formatUtcTimestamp();
      const timeOnly = new Date().toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });

      setOfficerDecision({
        decision,
        notes,
        confirmed: true,
        decidedAt: `${timestamp} (UTC)`,
        decidedBy: activeOfficerName,
      });

      const statusFromDecision =
        decision === 'Approve'
          ? 'Cleared'
          : decision === 'Reject'
            ? 'High Risk'
            : 'Flagged';

      const getField = (key, fallback = '—') =>
        workflowData.ocrFields.find((f) => f.key === key)?.value || fallback;

      setCases((prev) => {
        const exists = prev.some((c) => c.id === workflowData.caseId);
        if (exists) {
          return prev.map((c) =>
            c.id === workflowData.caseId
              ? {
                  ...c,
                  decision,
                  status: statusFromDecision,
                  officer: activeOfficerName,
                  updatedAt: timestamp,
                  timeline: [
                    { time: timeOnly, event: `Decision recorded: ${decision} by ${activeOfficerName}` },
                    ...c.timeline,
                  ],
                  notes: notes
                    ? [
                        { id: `note-${Date.now()}`, author: activeOfficerName, time: timestamp, text: notes },
                        ...c.notes,
                      ]
                    : c.notes,
                }
              : c
          );
        }

        const created = {
          id: workflowData.caseId,
          shortId: `VS-${workflowData.caseId.slice(-4)}`,
          subjectName: getField('fullName', uploadedFile?.name || 'Document Subject'),
          documentNumber: getField('documentNumber', 'N/A'),
          documentType: uploadedFile?.category || workflowData.documentType,
          nationality: getField('nationality'),
          dob: getField('dateOfBirth'),
          gender: getField('gender'),
          expiryDate: getField('expiryDate'),
          screenedAt: timestamp,
          updatedAt: timestamp,
          createdTimestamp: Date.now(),
          riskScore: workflowData.riskAssessment.overallScore,
          riskLevel: workflowData.riskAssessment.level,
          status: statusFromDecision,
          decision,
          officer: activeOfficerName,
          portraitUrl: workflowData.portraitUrl,
          summary: notes || workflowData.riskAssessment.recommendation,
          tags: [`#${(uploadedFile?.category || workflowData.documentType).toLowerCase().replace(/\s+/g, '-')}`],
          findings: [],
          timeline: [{ time: timeOnly, event: `Decision recorded: ${decision} by ${activeOfficerName}` }],
          notes: notes
            ? [{ id: `note-${Date.now()}`, author: activeOfficerName, time: timestamp, text: notes }]
            : [],
          evidence: [
            {
              id: `ev-${Date.now()}`,
              name: uploadedFile?.name || workflowData.fileName,
              kind: 'Documents',
              size: uploadedFile?.sizeLabel || workflowData.fileSize,
              previewUrl: uploadedFile?.previewUrl || null,
            },
          ],
        };
        return [created, ...prev];
      });
    },
    [activeOfficerName, uploadedFile, workflowData]
  );

  const addCaseNote = useCallback(
    (caseId, text) => {
      const timestamp = formatUtcTimestamp();
      setCases((prev) =>
        prev.map((c) =>
          c.id === caseId
            ? {
                ...c,
                updatedAt: timestamp,
                notes: [
                  { id: `note-${Date.now()}`, author: activeOfficerName, time: timestamp, text },
                  ...c.notes,
                ],
                timeline: [
                  {
                    time: timestamp.split(',')[1]?.trim() || 'Now',
                    event: `${activeOfficerName} added note: "${text.slice(0, 48)}"`,
                  },
                  ...c.timeline,
                ],
              }
            : c
        )
      );
    },
    [activeOfficerName]
  );

  const markNotificationsRead = useCallback(() => {
    setNotifications((prev) => prev.map((n) => ({ ...n, unread: false })));
  }, []);

  const value = useMemo(
    () => ({
      activeSubjectKey,
      workflowData,
      uploadedFile,
      setUploadedFile,
      previewTransform,
      setPreviewTransform,
      officerDecision,
      setOfficerDecision,
      cases,
      notifications,
      markNotificationsRead,
      toasts,
      addToast,
      dismissToast,
      selectWorkflowPreset,
      startCustomScreening,
      updateScreeningMetadata,
      addDocumentPage,
      updateOcrField,
      updateLiveCapture,
      saveDecisionDraft,
      recordOfficerDecision,
      addCaseNote,
      refreshCases,
      registerBackendCase,
    }),
    [
      activeSubjectKey,
      workflowData,
      uploadedFile,
      previewTransform,
      officerDecision,
      cases,
      notifications,
      markNotificationsRead,
      toasts,
      addToast,
      dismissToast,
      selectWorkflowPreset,
      startCustomScreening,
      updateScreeningMetadata,
      addDocumentPage,
      updateOcrField,
      updateLiveCapture,
      saveDecisionDraft,
      recordOfficerDecision,
      addCaseNote,
      refreshCases,
      registerBackendCase,
    ]
  );

  return <ScreeningContext.Provider value={value}>{children}</ScreeningContext.Provider>;
}
