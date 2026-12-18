import { useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowLeft,
  Calendar,
  CheckCircle2,
  Clock,
  Download,
  FileText,
  FolderSearch,
  MessageSquarePlus,
  Share2,
  ShieldCheck,
  User,
} from 'lucide-react';
import DashboardLayout from '../../common/layouts/DashboardLayout';
import RiskBadge from '../../common/components/RiskBadge/RiskBadge';
import Button from '../../common/components/Button/Button';
import Modal from '../../common/components/Modal/Modal';
import { useScreening } from '../../hooks/useScreening';
import { fetchCaseById } from '../../services/caseService';
import { downloadJson, triggerPrintPdf } from '../../common/scripts/common';
import { CASE_TABS } from './CaseDetails.js';
import './CaseDetails.css';

export default function CaseDetails() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { cases, addCaseNote, addToast } = useScreening();
  const [fetchedCase, setFetchedCase] = useState(null);

  const localMatch = id
    ? cases.find((c) => c.id === id || c.backendId === id || c.shortId === id) || null
    : cases[0];
  const activeCase = localMatch || fetchedCase;

  useEffect(() => {
    if (!id || localMatch) return;
    let cancelled = false;
    fetchCaseById(id)
      .then((item) => {
        if (!cancelled && item) setFetchedCase(item);
      })
      .catch(() => {
        // Case remains null -> renders Not Found UI
      });
    return () => {
      cancelled = true;
    };
  }, [id, localMatch]);

  const [activeTab, setActiveTab] = useState('overview');
  const [noteOpen, setNoteOpen] = useState(false);
  const [noteText, setNoteText] = useState('');
  const [evidenceFilter, setEvidenceFilter] = useState('All');
  const [selectedEvidence, setSelectedEvidence] = useState(null);

  if (!activeCase) {
    return (
      <DashboardLayout
        title="Case"
        accentTitle="Not Found"
        subtitle="The requested screening case ID could not be located."
        breadcrumbs={[
          { label: 'Workspace', path: '/dashboard' },
          { label: 'Cases', path: '/history' },
          { label: id || 'Unknown' },
        ]}
        bannerIcon={FolderSearch}
      >
        <section className="vs-card vs-case__panel">
          <h2>Case {id} was not found</h2>
          <p>
            It may have been cleared from your local browser session or the case identifier is invalid.
          </p>
          <div>
            <Button variant="primary" onClick={() => navigate('/history')}>
              <ArrowLeft size={15} aria-hidden="true" />
              <span>Return to Screening History</span>
            </Button>
          </div>
        </section>
      </DashboardLayout>
    );
  }

  const handleAddNote = (e) => {
    e.preventDefault();
    if (!noteText.trim()) return;
    addCaseNote(activeCase.id, noteText.trim());
    setNoteText('');
    setNoteOpen(false);
    addToast({
      type: 'success',
      title: 'Case Note Added',
      message: `Audit note appended to ${activeCase.id}.`,
    });
  };

  const handleShare = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      addToast({
        type: 'info',
        title: 'Case Link Copied',
        message: `${activeCase.id} reference URL copied to clipboard.`,
      });
    } catch {
      addToast({
        type: 'info',
        title: 'Case Reference',
        message: `Share case ID ${activeCase.id} (${window.location.pathname}).`,
      });
    }
  };

  const filteredEvidence =
    evidenceFilter === 'All'
      ? activeCase.evidence
      : activeCase.evidence.filter((ev) => ev.kind === evidenceFilter);

  return (
    <DashboardLayout
      title="Case"
      accentTitle="Details"
      subtitle="Complete case information, forensic findings, evidence gallery, and officer timeline."
      breadcrumbs={[
        { label: 'Workspace', path: '/dashboard' },
        { label: 'Cases', path: '/history' },
        { label: activeCase.id },
      ]}
      bannerIcon={FolderSearch}
      headerActions={
        <>
          <Button variant="secondary" size="sm" onClick={() => navigate('/history')}>
            <ArrowLeft size={14} aria-hidden="true" />
            <span>Back to Cases</span>
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => downloadJson(activeCase, `${activeCase.id}.json`)}
          >
            <Download size={14} aria-hidden="true" />
            <span>Download Case</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={triggerPrintPdf}>
            <FileText size={14} aria-hidden="true" />
            <span>Print PDF</span>
          </Button>
          <Button variant="secondary" size="sm" onClick={handleShare}>
            <Share2 size={14} aria-hidden="true" />
            <span>Share</span>
          </Button>
          <Button variant="primary" size="sm" onClick={() => setNoteOpen(true)}>
            <MessageSquarePlus size={14} aria-hidden="true" />
            <span>Add Note</span>
          </Button>
        </>
      }
    >
      {/* Case Header Strip */}
      <section className="vs-card vs-card--glow-blue vs-case__header-card">
        <div className="vs-case__id-block">
          <div className="vs-case__id-row">
            <h2>{activeCase.id}</h2>
            <RiskBadge level={activeCase.status} />
          </div>
          <div className="vs-case__dates">
            <span>
              <Calendar size={14} aria-hidden="true" /> Created: {activeCase.screenedAt}
            </span>
            <span>
              <Clock size={14} aria-hidden="true" /> Last Updated: {activeCase.updatedAt}
            </span>
            <span>
              <User size={14} aria-hidden="true" /> Officer: {activeCase.officer}
            </span>
          </div>
        </div>

        <div className="vs-case__metrics-strip">
          <div className="vs-case__score-pill">
            <span>Risk Score</span>
            <strong>{activeCase.riskScore}/100</strong>
            <RiskBadge level={activeCase.riskLevel} label={`${activeCase.riskLevel} Risk`} />
          </div>
          <div className="vs-case__decision-pill">
            <span>Officer Decision</span>
            <RiskBadge level={activeCase.decision} />
          </div>
        </div>
      </section>

      {/* Case Section Tabs */}
      <nav className="vs-tabs" aria-label="Case sections">
        {CASE_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={`vs-tab ${activeTab === tab.id ? 'is-active' : ''}`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
            {tab.id === 'evidence' && ` (${activeCase.evidence.length})`}
            {tab.id === 'notes' && ` (${activeCase.notes.length})`}
          </button>
        ))}
      </nav>

      {/* Tab Content */}
      {activeTab === 'overview' && (
        <div className="vs-case__grid">
          {/* Subject Information */}
          <section className="vs-card vs-card--glow-blue vs-case__panel">
            <div className="vs-card-head__title">
              <User size={18} aria-hidden="true" />
              <h3>Subject &amp; Document Information</h3>
            </div>
            <div className="vs-case__subject">
              <img src={activeCase.portraitUrl} alt={activeCase.subjectName} />
              <dl className="vs-kv-list">
                <div><dt>Full Name</dt><dd>{activeCase.subjectName}</dd></div>
                <div><dt>Nationality</dt><dd>{activeCase.nationality}</dd></div>
                <div><dt>Date of Birth</dt><dd>{activeCase.dob}</dd></div>
                <div><dt>Gender</dt><dd>{activeCase.gender}</dd></div>
                <div><dt>Document Type</dt><dd>{activeCase.documentType}</dd></div>
                <div><dt>Document No.</dt><dd>{activeCase.documentNumber}</dd></div>
                <div><dt>Expiry Date</dt><dd>{activeCase.expiryDate}</dd></div>
              </dl>
            </div>
          </section>

          {/* Screening Results */}
          <section className="vs-card vs-card--glow-purple vs-case__panel">
            <div className="vs-card-head__title">
              <ShieldCheck size={18} aria-hidden="true" />
              <h3>Screening Results</h3>
            </div>
            <ul className="vs-case__results-list">
              <li>
                <span><CheckCircle2 size={15} className="ok" /> Document Validation</span>
                <RiskBadge level={activeCase.riskLevel === 'High' ? 'Failed' : 'Passed'} />
              </li>
              <li>
                <span><CheckCircle2 size={15} className="ok" /> Tampering Detection</span>
                <RiskBadge level={activeCase.riskScore > 35 ? 'Review' : 'Passed'} />
              </li>
              <li>
                <span><CheckCircle2 size={15} className="ok" /> Face Verification</span>
                <RiskBadge level={activeCase.riskLevel === 'High' ? 'Mismatch' : 'Matched'} />
              </li>
              <li>
                <span><CheckCircle2 size={15} className="ok" /> Risk Assessment</span>
                <RiskBadge level={activeCase.riskLevel} label={`${activeCase.riskScore}/100`} />
              </li>
            </ul>

            <div className="vs-case__summary-box">
              <strong>Case Summary</strong>
              <p>{activeCase.summary}</p>
              <div className="vs-case__tags">
                {activeCase.tags.map((tag) => (
                  <span key={tag}>{tag}</span>
                ))}
              </div>
            </div>
          </section>

          {/* Key Findings */}
          <section className="vs-card vs-case__panel">
            <div className="vs-card-head__title">
              <AlertTriangle size={18} aria-hidden="true" />
              <h3>Key Findings</h3>
            </div>
            {activeCase.findings.length === 0 ? (
              <p className="vs-case__empty-note">No anomalies or fraud indicators recorded.</p>
            ) : (
              <div className="vs-case__findings">
                {activeCase.findings.map((f, idx) => (
                  <div key={idx} className="vs-case__finding-item">
                    <div className="vs-case__finding-top">
                      <strong>{f.title}</strong>
                      <RiskBadge level={f.severity} />
                    </div>
                    <p>{f.detail}</p>
                    <small>Module: {f.module}</small>
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Timeline */}
          <section className="vs-card vs-case__panel">
            <div className="vs-card-head__title">
              <Clock size={18} aria-hidden="true" />
              <h3>Case Timeline</h3>
            </div>
            <ul className="vs-case__timeline">
              {activeCase.timeline.map((t, i) => (
                <li key={i}>
                  <span className="time">{t.time}</span>
                  <span className="dot" aria-hidden="true" />
                  <span className="desc">{t.event}</span>
                </li>
              ))}
            </ul>
          </section>
        </div>
      )}

      {activeTab === 'evidence' && (
        <section className="vs-card vs-case__panel">
          <div className="vs-card-head">
            <h3>Evidence Gallery</h3>
            <div className="vs-chip-group">
              {['All', 'Documents', 'Images', 'Reports'].map((kind) => (
                <button
                  key={kind}
                  type="button"
                  className={`vs-chip ${evidenceFilter === kind ? 'is-active' : ''}`}
                  onClick={() => setEvidenceFilter(kind)}
                >
                  {kind}
                </button>
              ))}
            </div>
          </div>

          {filteredEvidence.length === 0 ? (
            <p className="vs-case__empty-note">No evidence files in this category.</p>
          ) : (
            <div className="vs-case__evidence-grid">
              {filteredEvidence.map((ev) => (
                <button
                  key={ev.id}
                  type="button"
                  className="vs-case__evidence-card"
                  onClick={() => setSelectedEvidence(ev)}
                >
                  <div className="vs-case__evidence-thumb">
                    <img src={ev.previewUrl || activeCase.portraitUrl} alt={ev.name} />
                  </div>
                  <strong>{ev.name}</strong>
                  <span>{ev.kind} • {ev.size}</span>
                </button>
              ))}
            </div>
          )}
        </section>
      )}

      {activeTab === 'results' && (
        <section className="vs-card vs-case__panel">
          <h3>Multi-Module Findings ({activeCase.id})</h3>
          <div className="vs-case__findings">
            {activeCase.findings.length > 0 ? (
              activeCase.findings.map((f, idx) => (
                <div key={idx} className="vs-case__finding-item">
                  <div className="vs-case__finding-top">
                    <strong>{f.title}</strong>
                    <RiskBadge level={f.severity} />
                  </div>
                  <p>{f.detail}</p>
                </div>
              ))
            ) : (
              <p className="vs-case__empty-note">All automated checks cleared cleanly.</p>
            )}
          </div>
        </section>
      )}

      {activeTab === 'timeline' && (
        <section className="vs-card vs-case__panel">
          <h3>Full Audit Timeline</h3>
          <ul className="vs-case__timeline">
            {activeCase.timeline.map((t, i) => (
              <li key={i}>
                <span className="time">{t.time}</span>
                <span className="dot" aria-hidden="true" />
                <span className="desc">{t.event}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {activeTab === 'notes' && (
        <section className="vs-card vs-case__panel">
          <div className="vs-card-head">
            <h3>Officer Case Notes</h3>
            <Button variant="primary" size="sm" onClick={() => setNoteOpen(true)}>
              <MessageSquarePlus size={14} />
              <span>Add Note</span>
            </Button>
          </div>
          {activeCase.notes.length === 0 ? (
            <p className="vs-case__empty-note">No officer notes added yet.</p>
          ) : (
            <div className="vs-case__notes-list">
              {activeCase.notes.map((n) => (
                <div key={n.id} className="vs-case__note-item">
                  <div className="vs-case__note-meta">
                    <strong>{n.author}</strong>
                    <span>{n.time}</span>
                  </div>
                  <p>{n.text}</p>
                </div>
              ))}
            </div>
          )}
        </section>
      )}

      <Modal
        isOpen={noteOpen}
        onClose={() => setNoteOpen(false)}
        title={`Add Officer Note — ${activeCase.id}`}
        subtitle="Record audit reasoning or secondary inspection observations"
        maxWidth="500px"
      >
        <form onSubmit={handleAddNote} className="vs-case__note-form">
          <label className="vs-field">
            <span className="vs-field__label">Note *</span>
            <textarea
              rows={4}
              required
              className="vs-textarea"
              value={noteText}
              onChange={(e) => setNoteText(e.target.value)}
              placeholder="Enter officer verification note..."
              autoFocus
            />
          </label>
          <div className="vs-modal-actions">
            <Button variant="secondary" onClick={() => setNoteOpen(false)}>
              Cancel
            </Button>
            <Button type="submit" variant="primary">
              Save Note
            </Button>
          </div>
        </form>
      </Modal>

      <Modal
        isOpen={Boolean(selectedEvidence)}
        onClose={() => setSelectedEvidence(null)}
        title={selectedEvidence ? `Artifact: ${selectedEvidence.name}` : ''}
        subtitle={selectedEvidence ? `${selectedEvidence.kind} • ${selectedEvidence.size}` : ''}
        maxWidth="540px"
      >
        {selectedEvidence && (
          <div className="vs-case__evidence-preview">
            <img
              src={selectedEvidence.previewUrl || activeCase.portraitUrl}
              alt={selectedEvidence.name}
              style={{ width: '100%', maxHeight: '320px', objectFit: 'contain', borderRadius: '10px' }}
            />
            <div className="vs-modal-actions">
              <Button
                variant="secondary"
                onClick={() => downloadJson({ caseId: activeCase.id, artifact: selectedEvidence }, `${selectedEvidence.name}.json`)}
              >
                <Download size={14} aria-hidden="true" />
                <span>Download Metadata</span>
              </Button>
              <Button variant="primary" onClick={() => setSelectedEvidence(null)}>
                Close
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </DashboardLayout>
  );
}
