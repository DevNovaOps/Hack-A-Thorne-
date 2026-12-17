import { createContext, useCallback, useMemo, useState } from 'react';
import { INITIAL_CASES } from '../data/mockCases';
import { INITIAL_WORKFLOW_SUBJECTS } from '../data/mockScreenings';

export const ScreeningContext = createContext(null);

export function ScreeningProvider({ children }) {
  const [activeSubjectKey, setActiveSubjectKey] = useState('emily');
  const [workflowData, setWorkflowData] = useState(() => structuredClone(INITIAL_WORKFLOW_SUBJECTS.emily));
  const [uploadedFile, setUploadedFile] = useState({
    name: INITIAL_WORKFLOW_SUBJECTS.emily.fileName,
    sizeLabel: INITIAL_WORKFLOW_SUBJECTS.emily.fileSize,
    type: 'application/pdf',
    previewUrl: null,
    isImage: false,
    category: 'Passport',
    caseRef: INITIAL_WORKFLOW_SUBJECTS.emily.caseId,
    remarks: '',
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
  });

  const [cases, setCases] = useState(INITIAL_CASES);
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

  const selectWorkflowPreset = useCallback((presetKey, fileMeta = null) => {
    const base = structuredClone(
      INITIAL_WORKFLOW_SUBJECTS[presetKey] || INITIAL_WORKFLOW_SUBJECTS.emily
    );
    setActiveSubjectKey(presetKey);
    setWorkflowData(base);
    setPreviewTransform({ zoom: 100, rotation: 0, cropped: false });
    setOfficerDecision({
      decision: base.defaultDecision,
      notes: base.defaultNotes,
      confirmed: false,
      decidedAt: 'Pending confirmation',
    });

    if (fileMeta) {
      setUploadedFile(fileMeta);
    } else {
      setUploadedFile({
        name: base.fileName,
        sizeLabel: base.fileSize,
        type: base.fileName.endsWith('.pdf') ? 'application/pdf' : 'image/jpeg',
        previewUrl: null,
        isImage: !base.fileName.endsWith('.pdf'),
        category: base.documentType,
        caseRef: base.caseId,
        remarks: '',
      });
    }
  }, []);

  const updateOcrField = useCallback((fieldKey, nextValue) => {
    setWorkflowData((prev) => ({
      ...prev,
      ocrFields: prev.ocrFields.map((f) =>
        f.key === fieldKey ? { ...f, value: nextValue, reviewRequired: false } : f
      ),
    }));
  }, []);

  const updateLiveCapture = useCallback((imageUrl) => {
    setWorkflowData((prev) => ({
      ...prev,
      liveCaptureUrl: imageUrl,
    }));
  }, []);

  const recordOfficerDecision = useCallback(
    ({ decision, notes }) => {
      const timestamp = new Date().toLocaleString('en-GB', {
        day: '2-digit',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
      setOfficerDecision({
        decision,
        notes,
        confirmed: true,
        decidedAt: `${timestamp} (UTC)`,
      });

      const statusFromDecision =
        decision === 'Approve'
          ? 'Cleared'
          : decision === 'Reject'
            ? 'High Risk'
            : 'Flagged';

      setCases((prev) => {
        const exists = prev.some((c) => c.id === workflowData.caseId);
        if (exists) {
          return prev.map((c) =>
            c.id === workflowData.caseId
              ? {
                  ...c,
                  decision,
                  status: statusFromDecision,
                  updatedAt: timestamp,
                  notes: notes
                    ? [
                        { id: `note-${Date.now()}`, author: 'Officer Tan', time: timestamp, text: notes },
                        ...c.notes,
                      ]
                    : c.notes,
                }
              : c
          );
        }
        return prev;
      });
    },
    [workflowData.caseId]
  );

  const addCaseNote = useCallback((caseId, text) => {
    const timestamp = new Date().toLocaleString('en-GB', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
    setCases((prev) =>
      prev.map((c) =>
        c.id === caseId
          ? {
              ...c,
              updatedAt: timestamp,
              notes: [{ id: `note-${Date.now()}`, author: 'Officer Tan', time: timestamp, text }, ...c.notes],
              timeline: [{ time: timestamp.split(',')[1]?.trim() || 'Now', event: `Officer note added: "${text.slice(0, 48)}"` }, ...c.timeline],
            }
          : c
      )
    );
  }, []);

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
      updateOcrField,
      updateLiveCapture,
      recordOfficerDecision,
      addCaseNote,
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
      updateOcrField,
      updateLiveCapture,
      recordOfficerDecision,
      addCaseNote,
    ]
  );

  return <ScreeningContext.Provider value={value}>{children}</ScreeningContext.Provider>;
}
