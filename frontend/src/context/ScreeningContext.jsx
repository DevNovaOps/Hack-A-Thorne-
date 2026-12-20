import { createContext, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useAuth } from '../hooks/useAuth';
import { fetchScreeningCases } from '../services/caseService';
import {
  fetchDocumentOcrResults,
  processDocumentOcr,
  updateExtractedOcrFields,
} from '../services/ocrService';
import {
  fetchDocumentValidationResults,
  runDocumentValidation,
} from '../services/validationService';
import {
  fetchDocumentForensicResults,
  runForensicAnalysis,
} from '../services/forensicsService';

export const ScreeningContext = createContext(null);

const EMPTY_WORKFLOW_DATA = {
  id: null,
  caseId: '',
  fileName: '',
  fileSize: '—',
  resolution: '—',
  qualityScore: null,
  pages: 1,
  documentType: 'Passport',
  screeningType: 'Identity & Document Screening',
  remarks: '',
  officer: '',
  portraitUrl: null,
  liveCaptureUrl: null,
  ocrFields: [],
  rawOcrLines: [],
  ocrMeta: null,
  mrzData: null,
  validationChecks: [],
  validationSummary: null,
  tamperingModules: [],
  forensicAnalysis: null,
  forensicFindings: [],
  forensicSummary: null,
  forensicPageCount: 1,
  forensicAnalyzedPages: [],
  faceVerification: {
    similarity: null,
    verdict: 'Not Implemented',
    liveness: 'Pending Phase 4+ AI Module',
    quality: '—',
    consistency: '—',
    landmarksCount: 0,
  },
  riskAssessment: {
    overallScore: null,
    level: 'Pending',
    factors: [],
    recommendation: 'AI risk scoring is scheduled for a subsequent phase.',
  },
  defaultDecision: 'Pending',
  defaultNotes: '',
};

function mapOcrResultToWorkflow(ocrPayload) {
  const result = ocrPayload?.result;
  if (!result) return null;

  const fields = (result.fields || []).map((f) => ({
    key: f.field_name,
    label: f.field_label,
    value: f.extracted_value || '',
    normalizedValue: f.normalized_value || '',
    transliteratedValue: f.transliterated_value || '',
    translatedValue: f.translated_value || '',
    sourceLanguage: f.source_language || '',
    confidence: f.confidence !== null && f.confidence !== undefined ? Number(f.confidence) : null,
    fieldConfidence: f.field_confidence !== null && f.field_confidence !== undefined ? Number(f.field_confidence) : null,
    sourcePage: f.source_page || 1,
    boundingBox: f.bounding_box || null,
    extractionStatus: f.extraction_status,
    validationStatus: f.validation_status,
    isManuallyEdited: Boolean(f.is_manually_edited),
    reviewRequired:
      f.extraction_status === 'REQUIRES_REVIEW' ||
      f.extraction_status === 'UNREADABLE' ||
      f.extraction_status === 'NOT_DETECTED' ||
      (typeof f.confidence === 'number' && Number(f.confidence) < 80),
  }));

  const rawLines = result.raw_text ? result.raw_text.split('\n').filter(Boolean) : [];

  return {
    ocrFields: fields,
    rawOcrLines: rawLines,
    mrzData: result.mrz_data || null,
    ocrMeta: {
      jobId: result.job?.id,
      status: result.job?.status,
      version: result.job?.version,
      engineName: result.job?.engine_name,
      engineVersion: result.job?.engine_version,
      modelVersion: result.job?.model_version || '',
      selectedBackend: result.job?.selected_backend || 'auto',
      pageCount: result.job?.page_count,
      durationMs: result.job?.duration_ms,
      averageConfidence:
        result.average_confidence !== null && result.average_confidence !== undefined
          ? Number(result.average_confidence)
          : null,
      fieldExtractionConfidence:
        result.field_extraction_confidence !== null && result.field_extraction_confidence !== undefined
          ? Number(result.field_extraction_confidence)
          : null,
      detectedLanguage: result.detected_language || 'unknown',
      detectedLanguageName: result.detected_language_name || 'Unknown',
      detectedLanguages: Array.isArray(result.detected_languages) ? result.detected_languages : [],
      detectedScript: result.detected_script || 'UNKNOWN',
      detectedScripts: Array.isArray(result.detected_scripts) ? result.detected_scripts : [],
      languageConfidence:
        result.language_confidence !== null && result.language_confidence !== undefined
          ? Number(result.language_confidence)
          : null,
      isMixedLanguage: Boolean(result.is_mixed_language),
      isRtl: Boolean(result.is_rtl),
      languageDetails: result.language_details || {},
      detectedDocumentType: result.detected_document_type,
      documentSubtype: result.document_subtype || '',
      classificationConfidence:
        result.classification_confidence !== null && result.classification_confidence !== undefined
          ? Number(result.classification_confidence)
          : null,
      classificationStatus: result.classification_status,
      mrzDetected: Boolean(result.mrz_detected),
    },
  };
}

function mapValidationResultsToWorkflow(valPayload) {
  const rows = valPayload?.results || [];
  const statusMap = {
    PASS: 'Passed',
    FAIL: 'Failed',
    WARNING: 'Review',
    NEEDS_REVIEW: 'Review',
    NOT_APPLICABLE: 'N/A',
  };
  return {
    validationChecks: rows.map((r) => ({
      id: r.rule_id,
      backendId: r.id,
      label: r.rule_label,
      finding: r.explanation,
      status: statusMap[r.validation_status] || 'Review',
      rawStatus: r.validation_status,
      severity: r.severity,
      relatedField: r.related_field,
      evidence: r.evidence || {},
    })),
    validationSummary: valPayload?.summary || null,
  };
}

export function ScreeningProvider({ children }) {
  const { user, isAuthenticated } = useAuth();
  const activeOfficerName = user?.full_name || user?.name || user?.email || '';

  const [workflowData, setWorkflowData] = useState(EMPTY_WORKFLOW_DATA);
  const [uploadedFile, setUploadedFile] = useState(null);
  const [previewTransform, setPreviewTransform] = useState({
    zoom: 100,
    rotation: 0,
    cropped: false,
  });
  const [officerDecision, setOfficerDecision] = useState({
    decision: 'Pending',
    notes: '',
    confirmed: false,
    decidedAt: 'Pending confirmation',
    decidedBy: '',
  });

  const [cases, setCases] = useState([]);
  const [casesLoading, setCasesLoading] = useState(false);
  const [casesError, setCasesError] = useState('');
  const [notifications, setNotifications] = useState([]);
  const [toasts, setToasts] = useState([]);
  const inFlightOcrRef = useRef(new Map());
  const inFlightValidationRef = useRef(new Map());
  const inFlightForensicsRef = useRef(new Map());
  const latestForensicReqRef = useRef({ documentId: null, page: 1, seq: 0 });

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

  const refreshCases = useCallback(async () => {
    if (!isAuthenticated) {
      setCases([]);
      return;
    }
    try {
      setCasesLoading(true);
      setCasesError('');
      const backendCases = await fetchScreeningCases();
      setCases(backendCases);
    } catch (err) {
      setCasesError(err?.message || 'Unable to load screening cases.');
    } finally {
      setCasesLoading(false);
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

  const startCustomScreening = useCallback(
    ({ fileMeta, screeningType, caseRef, remarks }) => {
      const resolvedCaseId = (caseRef || '').trim() || fileMeta?.caseRef || '';
      setPreviewTransform({ zoom: 100, rotation: 0, cropped: false });
      setUploadedFile({
        ...fileMeta,
        caseRef: resolvedCaseId,
        screeningType: screeningType || 'Identity & Document Screening',
        remarks: remarks || '',
        extraPages: fileMeta?.extraPages || [],
      });
      setWorkflowData({
        ...EMPTY_WORKFLOW_DATA,
        id: fileMeta?.documentId || null,
        caseId: resolvedCaseId,
        fileName: fileMeta?.name || '',
        fileSize: fileMeta?.sizeLabel || '—',
        resolution: fileMeta?.resolution || '—',
        qualityScore: fileMeta?.qualityScore ?? null,
        documentType: fileMeta?.category || 'Passport',
        screeningType: screeningType || 'Identity & Document Screening',
        remarks: remarks || '',
        officer: activeOfficerName,
        portraitUrl: fileMeta?.isImage ? fileMeta?.previewUrl : null,
        liveCaptureUrl: fileMeta?.isImage ? fileMeta?.previewUrl : null,
      });
      setOfficerDecision({
        decision: 'Pending',
        notes: remarks || '',
        confirmed: false,
        decidedAt: 'Pending confirmation',
        decidedBy: activeOfficerName,
      });
      return resolvedCaseId;
    },
    [activeOfficerName]
  );

  const updateScreeningMetadata = useCallback(({ caseRef, screeningType, remarks }) => {
    setUploadedFile((prev) =>
      prev
        ? {
            ...prev,
            caseRef: caseRef ?? prev.caseRef,
            screeningType: screeningType || prev.screeningType,
            remarks: remarks ?? prev.remarks,
          }
        : prev
    );
    setWorkflowData((prev) => ({
      ...prev,
      caseId: caseRef ?? prev.caseId,
      screeningType: screeningType || prev.screeningType,
      remarks: remarks ?? prev.remarks,
    }));
  }, []);

  const addDocumentPage = useCallback((pageMeta) => {
    setUploadedFile((prev) => {
      if (!prev) return prev;
      const existing = prev.extraPages || [];
      return {
        ...prev,
        extraPages: [...existing, pageMeta],
      };
    });
  }, []);

  const runOcrForDocument = useCallback(async (documentId, { force = false, language = 'auto', translate = false } = {}) => {
    if (!documentId) return null;
    if (!force && inFlightOcrRef.current.has(documentId)) {
      return inFlightOcrRef.current.get(documentId);
    }

    const jobPromise = (async () => {
      let payload = null;
      if (!force) {
        const existing = await fetchDocumentOcrResults(documentId);
        if (existing?.result) {
          payload = existing;
        }
      }
      if (!payload) {
        payload = await processDocumentOcr(documentId, { language, translate });
      }
      const mapped = mapOcrResultToWorkflow(payload);
      if (mapped) {
        setWorkflowData((prev) => ({
          ...prev,
          ...mapped,
          pages: mapped.ocrMeta?.pageCount || prev.pages,
        }));
      }
      return payload;
    })();

    inFlightOcrRef.current.set(documentId, jobPromise);
    try {
      return await jobPromise;
    } finally {
      if (inFlightOcrRef.current.get(documentId) === jobPromise) {
        inFlightOcrRef.current.delete(documentId);
      }
    }
  }, []);

  const updateOcrField = useCallback((fieldKey, newValue) => {
    setWorkflowData((prev) => ({
      ...prev,
      ocrFields: prev.ocrFields.map((f) =>
        f.key === fieldKey ? { ...f, value: newValue, isManuallyEdited: true } : f
      ),
    }));
  }, []);

  const persistEditedOcrFields = useCallback(async (documentId, fields) => {
    if (!documentId) return null;
    const payload = fields.map((f) => ({
      field_name: f.key,
      extracted_value: f.value,
    }));
    const res = await updateExtractedOcrFields(documentId, payload);
    const mapped = mapOcrResultToWorkflow(res);
    if (mapped) {
      setWorkflowData((prev) => ({ ...prev, ...mapped }));
    }
    return res;
  }, []);

  const runValidationForDocument = useCallback(async (documentId, { force = false } = {}) => {
    if (!documentId) return null;
    if (!force && inFlightValidationRef.current.has(documentId)) {
      return inFlightValidationRef.current.get(documentId);
    }

    const valPromise = (async () => {
      let payload = null;
      if (!force) {
        const existing = await fetchDocumentValidationResults(documentId);
        if (existing?.results?.length > 0) {
          payload = existing;
        }
      }
      if (!payload) {
        payload = await runDocumentValidation(documentId);
      }
      const mapped = mapValidationResultsToWorkflow(payload);
      setWorkflowData((prev) => ({
        ...prev,
        ...mapped,
      }));
      await refreshCases();
      return payload;
    })();

    inFlightValidationRef.current.set(documentId, valPromise);
    try {
      return await valPromise;
    } finally {
      if (inFlightValidationRef.current.get(documentId) === valPromise) {
        inFlightValidationRef.current.delete(documentId);
      }
    }
  }, [refreshCases]);

  const runForensicsForDocument = useCallback(async (documentId, { force = false, page = 1 } = {}) => {
    if (!documentId) return null;
    const lockKey = `${documentId}:${page}`;
    if (!force && inFlightForensicsRef.current.has(lockKey)) {
      return inFlightForensicsRef.current.get(lockKey);
    }

    const seq = latestForensicReqRef.current.seq + 1;
    latestForensicReqRef.current = { documentId, page: Number(page), seq };

    const forensicPromise = (async () => {
      let payload = null;
      if (!force) {
        const existing = await fetchDocumentForensicResults(documentId, { page });
        if (existing?.analysis) {
          payload = existing;
        }
      }
      if (!payload) {
        payload = await runForensicAnalysis(documentId, { page });
      }
      const isCurrent = latestForensicReqRef.current.seq === seq;
      setWorkflowData((prev) => {
        const nextAnalyzed = Array.isArray(payload?.analyzed_pages)
          ? payload.analyzed_pages
          : Array.from(new Set([...(prev.forensicAnalyzedPages || []), Number(page)])).sort((a, b) => a - b);
        if (!isCurrent) {
          return {
            ...prev,
            forensicPageCount: payload?.page_count || payload?.summary?.page_count || prev.forensicPageCount || 1,
            forensicAnalyzedPages: nextAnalyzed,
          };
        }
        return {
          ...prev,
          forensicAnalysis: payload?.analysis || null,
          forensicFindings: payload?.findings || payload?.analysis?.findings || [],
          forensicSummary: payload?.summary || payload?.analysis?.summary || null,
          forensicPageCount: payload?.page_count || payload?.summary?.page_count || prev.forensicPageCount || 1,
          forensicAnalyzedPages: nextAnalyzed,
        };
      });
      return payload;
    })();

    inFlightForensicsRef.current.set(lockKey, forensicPromise);
    try {
      return await forensicPromise;
    } finally {
      if (inFlightForensicsRef.current.get(lockKey) === forensicPromise) {
        inFlightForensicsRef.current.delete(lockKey);
      }
    }
  }, []);

  const loadForensicPageResults = useCallback(async (documentId, page = 1) => {
    if (!documentId) return null;
    const seq = latestForensicReqRef.current.seq + 1;
    latestForensicReqRef.current = { documentId, page: Number(page), seq };
    const payload = await fetchDocumentForensicResults(documentId, { page });
    if (latestForensicReqRef.current.seq !== seq) {
      return null;
    }
    setWorkflowData((prev) => ({
      ...prev,
      forensicAnalysis: payload?.analysis || null,
      forensicFindings: payload?.findings || payload?.analysis?.findings || [],
      forensicSummary: payload?.summary || payload?.analysis?.summary || null,
      forensicPageCount: payload?.page_count || prev.forensicPageCount || 1,
      forensicAnalyzedPages: Array.isArray(payload?.analyzed_pages) ? payload.analyzed_pages : prev.forensicAnalyzedPages || [],
    }));
    return payload;
  }, []);

  const updateLiveCapture = useCallback((url) => {
    setWorkflowData((prev) => ({
      ...prev,
      liveCaptureUrl: url,
    }));
  }, []);

  const saveDecisionDraft = useCallback(({ decision, notes }) => {
    setOfficerDecision((prev) => ({
      ...prev,
      decision,
      notes,
    }));
  }, []);

  const recordOfficerDecision = useCallback(
    ({ decision, notes }) => {
      setOfficerDecision({
        decision,
        notes,
        confirmed: true,
        decidedAt: new Date().toLocaleString('en-GB'),
        decidedBy: activeOfficerName,
      });
    },
    [activeOfficerName]
  );

  const addCaseNote = useCallback(
    (caseId, text) => {
      setCases((prev) =>
        prev.map((c) =>
          c.id === caseId
            ? {
                ...c,
                notes: [
                  { id: `note-${Date.now()}`, author: activeOfficerName, time: new Date().toLocaleString('en-GB'), text },
                  ...(c.notes || []),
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
      workflowData,
      uploadedFile,
      setUploadedFile,
      previewTransform,
      setPreviewTransform,
      officerDecision,
      setOfficerDecision,
      cases,
      casesLoading,
      casesError,
      notifications,
      markNotificationsRead,
      toasts,
      addToast,
      dismissToast,
      startCustomScreening,
      updateScreeningMetadata,
      addDocumentPage,
      runOcrForDocument,
      updateOcrField,
      persistEditedOcrFields,
      runValidationForDocument,
      runForensicsForDocument,
      loadForensicPageResults,
      updateLiveCapture,
      saveDecisionDraft,
      recordOfficerDecision,
      addCaseNote,
      refreshCases,
      registerBackendCase,
    }),
    [
      workflowData,
      uploadedFile,
      previewTransform,
      officerDecision,
      cases,
      casesLoading,
      casesError,
      notifications,
      markNotificationsRead,
      toasts,
      addToast,
      dismissToast,
      startCustomScreening,
      updateScreeningMetadata,
      addDocumentPage,
      runOcrForDocument,
      updateOcrField,
      persistEditedOcrFields,
      runValidationForDocument,
      runForensicsForDocument,
      loadForensicPageResults,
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
