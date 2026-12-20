# VeriShield AI — REST API Documentation (Phases 1–4)

Base URL: `http://127.0.0.1:8000/api`

All endpoints return standardized envelopes:
- Success: `{ "success": true, "message": "...", "data": {} }`
- Error: `{ "success": false, "message": "...", "errors": {} }`

---

## Phase 1 — System, Auth, Profile & Audit
- `GET /api/core/health/` (Public) — API & MySQL connectivity check.
- `POST /api/auth/register/`, `POST /api/auth/login/`, `POST /api/auth/logout/`, `POST /api/auth/token/refresh/`
- `GET /api/auth/me/`, `PATCH /api/auth/me/`
- `POST /api/auth/change-password/`, `POST /api/auth/forgot-password/`, `POST /api/auth/reset-password/`
- `GET /api/audit/logs/`

## Phase 2 — Documents, Screenings & Cases (Bearer JWT Required)
- `POST /api/documents/upload/` (`multipart/form-data`, `document`, `document_type`, `document_number?`)
- `GET /api/documents/`, `GET /api/documents/{id}/`, `GET /api/documents/{id}/content/`, `DELETE /api/documents/{id}/`
- **`GET /api/documents/{id}/pages/`** — Returns `{ document_id, mime_type, page_count, pages: [{ page, width, height, orientation }] }` (JWT + ownership enforced).
- **`GET /api/documents/{id}/pages/{page_num}/`** — Streams an in-memory `PyMuPDF` PNG render (`dpi=180`, clamped to `FORENSICS_MAX_IMAGE_DIM=2200`) of a private PDF or image page matched 1:1 with forensic overlays. Returns `image/png`, `X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`, `X-Page-Number`, `X-Page-Count` (`404` out of range, `401`/`403` auth/ownership).
- `POST /api/screenings/`, `GET /api/screenings/`, `GET /api/screenings/{id}/`, `PATCH /api/screenings/{id}/`
- `GET /api/cases/`, `GET /api/cases/{id}/`

## Phase 3 — OCR Extraction & Document Intelligence (Bearer JWT Required)
- **`POST /api/ocr/documents/{document_id}/process/`**
  - Runs OpenCV preprocessing, multi-page PDF/image decoding, RapidOCR extraction, MRZ parsing, classification, and schema-based field extraction.
  - Persists versioned `OCRJob`, `OCRResult`, and `ExtractedField` records in MySQL and updates linked `Screening.screening_status`.
  - Returns `201 Created` (`{ job, result }`) or `422 Unprocessable Entity` if unreadable/corrupted.
- **`GET /api/ocr/documents/{document_id}/results/`** — Returns latest `OCRResult` (with `fields`, `mrz_data`, `pages_data`) and versioned `jobs` history.
- **`PATCH /api/ocr/documents/{document_id}/fields/`** — `{ "fields": [{ "field_name": "...", "extracted_value": "..." }] }` saves manual edits (`is_manually_edited=True`).
- **`GET /api/ocr/jobs/{job_id}/`** & **`GET /api/ocr/jobs/{job_id}/results/`** — Job status and results by job UUID.

## Phase 3 — Document Validation Engine (Bearer JWT Required)
- **`POST /api/validation/documents/{document_id}/validate/`**
  - Runs deterministic rules (`REQ_FIELDS_CHECK`, `DATE_EXPIRY_CHECK`, `DATE_CHRONOLOGY_CHECK`, `DOC_NUMBER_FORMAT`, `MRZ_STRUCTURE_CHECK`, `CROSS_FIELD_MRZ_*`, `EXTRACTION_QUALITY`).
  - Persists versioned `DocumentValidationResult` rows and updates `Screening.screening_status = COMPLETED`.
  - Returns `201 Created` (`{ results, summary }`).
- **`GET /api/validation/documents/{document_id}/results/`** — Returns latest validation findings and counts (`pass`, `fail`, `warning`, `needs_review`, `not_applicable`).
- **`GET /api/validation/results/{result_id}/`** — Single validation finding detail (ownership enforced).

## Phase 3 — Live MySQL Dashboard & Analytics (Bearer JWT Required)
- **`GET /api/analytics/dashboard/?range=7d|30d`** — Real MySQL aggregations for KPI cards, screening activity, validation outcome distribution, document-type counts, and top validation findings.
- **`GET /api/analytics/reports/?range=30d|7d`** — Real MySQL aggregations for Reports & Analytics.

---

## Phase 3 Database Schema

- **`ocr_jobs`**: `id (UUID PK)`, `document_id (FK)`, `screening_id (FK, nullable)`, `user_id (FK)`, `version`, `status`, `engine_name`, `engine_version`, `page_count`, `duration_ms`, `error_message`, `created_at`, `started_at`, `completed_at`.
- **`ocr_results`**: `id (UUID PK)`, `job_id (OneToOne)`, `document_id (FK)`, `raw_text`, `pages_data (JSON)`, `average_confidence`, `detected_document_type`, `classification_confidence`, `classification_status`, `mrz_detected`, `mrz_data (JSON)`, `processed_image_paths (JSON)`, `created_at`.
- **`extracted_document_fields`**: `id (UUID PK)`, `ocr_result_id (FK)`, `field_name`, `field_label`, `extracted_value`, `confidence`, `source_page`, `bounding_box (JSON)`, `extraction_status`, `validation_status`, `is_manually_edited`, `created_at`, `updated_at`.
- **`document_validation_results`**: `id (UUID PK)`, `document_id (FK)`, `ocr_result_id (FK, nullable)`, `screening_id (FK, nullable)`, `user_id (FK)`, `version`, `rule_id`, `rule_label`, `validation_status`, `severity`, `explanation`, `related_field`, `evidence (JSON)`, `created_at`.

---

## Phase 4 — Document Tampering Detection & Forensic Analysis (Bearer JWT Required)
- **`POST /api/forensics/documents/{document_id}/analyze/`**
  - Body (optional): `{ "page": 1 }`. Validates `1 <= page <= page_count` (`400 Bad Request` if out of range).
  - Runs ELA (JPEG only; `NOT_APPLICABLE` for PNG/PDF), metadata inspection, ORB copy-move detection, image integrity (noise MAD + blockiness + `source_type`/`page_num`), OCR-coupled text-region analysis, portrait localization, and stamp/ink analysis (with heuristic `region_classification` and `circularity`).
  - Persists versioned `ForensicAnalysis` and `ForensicFinding` records in MySQL without modifying original uploads.
  - Returns `201 Created` (`{ analysis, findings, summary, page_count, analyzed_page }`) or `422 Unprocessable Entity` if unreadable/corrupted.
- **`GET /api/forensics/documents/{document_id}/results/?page=<n>`** — Returns latest `analysis`, `findings`, `summary`, version history `analyses`, `page_count`, `analyzed_pages`, and `requested_page`. When `?page=<n>` is provided, strictly filters to that page (`analysis: null` if page `n` has not been analyzed — never substitutes another page's overlay). Returns `400` if `page` is invalid or out of range.
- **`GET /api/forensics/analyses/{analysis_id}/`** — Single forensic analysis record (ownership enforced).
- **`GET /api/forensics/analyses/{analysis_id}/findings/`** — Findings list for an analysis (ownership enforced).
- **`GET /api/forensics/analyses/{analysis_id}/evidence/{evidence_key}/`** — Authenticated streaming of private PNG evidence (`ela_heatmap`, `copy_move_overlay`, `integrity_heatmap`, `text_overlay`, `portrait_overlay`, `stamp_overlay`) with `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store`.

### Phase 4 Database Schema
- **`forensic_analyses`**: `id (UUID PK)`, `document_id (FK)`, `screening_id (FK, nullable)`, `ocr_result_id (FK, nullable)`, `user_id (FK)`, `version`, `status`, `engine_version`, `summary (JSON)`, `evidence_paths (JSON)`, `duration_ms`, `error_message`, `started_at`, `completed_at`, `created_at`.
- **`forensic_findings`**: `id (UUID PK)`, `analysis_id (FK)`, `detection_type`, `status`, `severity`, `title`, `confidence (nullable)`, `description`, `algorithm_output (JSON)`, `evidence_reference`, `bounding_box (JSON, nullable)`, `created_at`.

---

## Independent AI Forensic Engine Integration (Bearer JWT Required)
- **`POST /api/forensics/documents/{document_id}/ai-analyze/`**
  - Body (optional): `{ "page": 1, "model": "trufor" }`.
  - Runs the independent repo-root `ai/` engine (`TruFor` primary; `CAT-Net` honestly returns `503 MODEL_UNAVAILABLE`). For PDFs, renders the requested page to an image (`input_source_type="pdf_rendered_page"`).
  - Returns `201 Created` (`{ analysis, page_count, analyzed_page }`), `503 Service Unavailable` when model/checkpoint/runtime is missing, or `422` for unsupported/corrupted inputs.
- **`GET /api/forensics/documents/{document_id}/ai-results/?page=<n>&model=<name>`** — Strictly page-filtered persisted AI inference history plus honest `models` registry & `device_info`.
- **`GET /api/forensics/ai-analyses/{analysis_id}/`** — Single `AIForensicAnalysis` record (ownership enforced).
- **`GET /api/forensics/ai-analyses/{analysis_id}/evidence/?kind=localization|reliability`** — Authenticated streaming of private AI Inferno/Viridis heatmaps (`X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`).

### AI Database Schema
- **`ai_forensic_analyses`**: `id (UUID PK)`, `document_id (FK)`, `screening_id (FK, nullable)`, `user_id (FK)`, `version`, `page_num`, `input_source_type`, `model_name`, `model_version`, `checkpoint_identifier`, `device`, `status`, `assessment`, `manipulation_score (nullable)`, `inference_time_ms (nullable)`, `regions (JSON)`, `localization_artifact_path`, `reliability_artifact_path`, `raw_metadata (JSON)`, `error_message`, `created_at`.

---

## Phase 5 — AI-Powered Face Verification (Bearer JWT Required)
- **`POST /api/face-verification/screenings/{screening_id}/verify/`**
  - `multipart/form-data`: `selfie` (JPEG/PNG/WEBP, max 5 MB), `consent_given=true` (**required**), `capture_source=camera|upload`, `page=1`.
  - Executes YuNet detection/landmarks, quality assessment, SFace 5-pt alignment & in-memory 128-D cosine similarity, and MiniFASNetV2 passive PAD (camera captures only; static uploads return `LIVENESS_NOT_VERIFIED`).
  - Returns `201 Created` (`{ verification }`), `400` (missing consent / invalid or oversized file), `422` (multi-face selfie / processing error), or `503` (missing weights).
- **`GET /api/face-verification/screenings/{screening_id}/results/`** — Latest verification, history, and model readiness (`models`).
- **`GET /api/face-verification/{verification_id}/`** — Single verification record (ownership enforced; never exposes embeddings or storage paths).
- **`GET /api/face-verification/{verification_id}/selfie/`** — Private short-lived selfie stream (`nosniff`, `Cache-Control: private, no-store`; `404` after retention purge).
- **`POST /api/face-verification/{verification_id}/review/`** — `{ "decision": "APPROVED"|"REJECTED"|"ESCALATED", "notes": "..." }` records explicit human officer review.

### Phase 5 Database Schema
- **`face_verifications`**: `id (UUID PK)`, `screening_id (FK)`, `document_id (FK)`, `user_id (FK)`, `version`, `source_page`, `capture_source`, `consent_given`, `consent_timestamp`, `selfie_storage_path`, `verification_status`, `model_name`, `model_version`, `detector_model`, `similarity_metric`, `similarity_score (nullable)`, `threshold_version`, `threshold_calibrated`, `document_face (JSON)`, `selfie_face (JSON)`, `document_quality (JSON)`, `selfie_quality (JSON)`, `liveness_status`, `liveness_details (JSON)`, `stages (JSON)`, `explanation`, `probability_disclaimer`, `error_message`, `processing_time_ms`, `manual_review_required`, `officer_review_decision`, `officer_review_notes`, `reviewed_by_id (FK nullable)`, `reviewed_at`, `created_at`, `updated_at`. *(No raw facial embeddings stored.)*

---

## Phase 6/7 — Explainable Composite Risk Assessment (`/api/risk-assessment/`)

All endpoints require JWT authentication and enforce screening ownership (`401`/`403`).

| Method | Endpoint | Purpose |
|---|---|---|
| `POST` | `/api/risk-assessment/screenings/{screening_id}/calculate/` | Compute and persist a new versioned `RiskAssessment` from real Phase 3–5 records |
| `GET` | `/api/risk-assessment/screenings/{screening_id}/` | Retrieve latest assessment and version history |
| `GET` | `/api/risk-assessment/{assessment_id}/` | Retrieve a single assessment with deduplicated findings |
| `GET` | `/api/risk-assessment/{assessment_id}/breakdown/` | Component breakdown, weights, completeness, and formula |
| `GET` | `/api/risk-assessment/{assessment_id}/findings/` | Deduplicated risk-contributing findings |
| `POST` | `/api/risk-assessment/{assessment_id}/review/` | Record officer decision (`APPROVED`, `ESCALATED`, `REJECTED`) with mandatory written notes (never mutates `risk_index`) |

### Provisional Methodology & Limitations
- **Weights** (`SCORING_VERSION = verishield-risk-v1.0-provisional`): Document Validation `25%`, OCR & Identity Consistency `20%`, Forensic Tampering Analysis `35%`, Biometric Verification `20%`.
- **Formula**: `risk_index = sum(score_i * weight_i) / sum(weight_i)` strictly over eligible modules with usable evidence (bounded `[0, 100]`).
- **Evidence coverage**: Fully evaluated modules earn `100%` of their weight; partially evaluated modules (e.g., static-image unverified liveness or traditional forensics without AI model) earn `70%`; unrun/unavailable/failed modules earn `0%`.
- **Bands**: `0–19.99 LOW`, `20–39.99 MODERATE`, `40–69.99 HIGH`, `70–100 CRITICAL`, or `INSUFFICIENT_EVIDENCE` (`risk_index = null`).
- **Honesty rules**: Physical damage is never penalized as digital tampering; missing metadata adds zero penalty; TruFor raw output is never treated as fraud probability; uncalibrated biometric similarity & static-image liveness remain review limitations, not spoof/mismatch penalties.

---

## Phase 8 — Screening Report, Enterprise PDF & JSON Export (`/api/reports/`)

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/reports/screenings/{screening_id}/` | Single-source-of-truth unified screening report JSON across all 8 stages |
| `GET` | `/api/reports/screenings/{screening_id}/pdf/` | Generate and download server-side ReportLab PDF (`application/pdf`, `VeriShield_Screening_Report_<CASE>.pdf`) |
| `GET` | `/api/reports/screenings/{screening_id}/export/` | Export masked, structured JSON report |
| `GET` | `/api/reports/screenings/{screening_id}/history/` | List generated/exported report versions |
| `GET` | `/api/reports/{report_record_id}/download/` | Re-download report pinned to its linked risk assessment version |

### PDF & Privacy Architecture
- Generated in memory via **ReportLab 4.x** (cover page with vector VeriShield emblem, executive summary with vector semicircular risk gauge + coverage bar, auto-paginating tables with `repeatRows=1`, running headers/footers with `Page X of Y`).
- Sensitive identifiers (passport/document numbers, Aadhaar numbers, MRZ lines) are masked before rendering to web, PDF, or JSON.
- Private filesystem paths, raw facial embeddings, and unauthenticated URLs are never exposed (`Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`).
