<p align="center">
  <img
    src="docs/assets/verishield-banner.jpg"
    alt="VeriShield AI – Intelligence Behind Every Identity"
    width="100%"
  />
</p>

<h1 align="center">VERISHIELD AI</h1>

<p align="center">
  <strong>Intelligence Behind Every Identity.</strong>
</p>

<p align="center">
  An AI-powered identity and document screening platform combining multilingual OCR, forensic tampering detection, biometric verification, and explainable risk assessment — built for <strong>Hackathon PS8</strong>.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Problem%20Statement-PS8-0A1628?style=for-the-badge&labelColor=0A1628&color=F97316" alt="Problem Statement PS8" />
  <img src="https://img.shields.io/badge/React-19-0A1628?style=for-the-badge&logo=react&logoColor=00D9FF&color=00D9FF" alt="React 19" />
  <img src="https://img.shields.io/badge/Vite-8-0A1628?style=for-the-badge&logo=vite&logoColor=A855F7&color=A855F7" alt="Vite 8" />
  <img src="https://img.shields.io/badge/Django-5.2-0A1628?style=for-the-badge&logo=django&logoColor=2589FF&color=2589FF" alt="Django 5.2" />
  <img src="https://img.shields.io/badge/DRF-Simple%20JWT-0A1628?style=for-the-badge&color=00D9FF" alt="DRF Simple JWT" />
  <img src="https://img.shields.io/badge/MySQL-8-0A1628?style=for-the-badge&logo=mysql&logoColor=2589FF&color=2589FF" alt="MySQL 8" />
  <img src="https://img.shields.io/badge/PyTorch-TruFor%20%2F%20OpenCV-0A1628?style=for-the-badge&logo=pytorch&logoColor=F97316&color=F97316" alt="PyTorch TruFor and OpenCV" />
</p>

<p align="center">
  <a href="#overview">Overview</a> •
  <a href="#system-architecture">Architecture</a> •
  <a href="#screening-workflow">Workflow</a> •
  <a href="#core-modules">Modules</a> •
  <a href="#screenshots">Screenshots</a> •
  <a href="#tech-stack">Tech Stack</a> •
  <a href="#installation">Installation</a> •
  <a href="#api-reference">API Reference</a> •
  <a href="#security--privacy">Security</a> •
  <a href="#testing--verification">Testing</a> •
  <a href="#roadmap">Roadmap</a>
</p>

---

<a id="overview"></a>

## Overview

Identity checkpoints and verification desks process passports, visas, national IDs, driving licences, permits, and travel authorizations under tight time pressure. Relying on isolated checks creates critical blind spots:

- **OCR alone** reads text without checking whether the page was digitally altered or whether the bearer matches the portrait.
- **Visual inspection alone** misses subtle ICAO 9303 MRZ check-digit errors, cross-field mismatches, or metadata anomalies.
- **Black-box AI scores** produce opaque numbers that officers cannot explain, audit, or defend during escalation.

**VeriShield AI** unifies intake, multilingual OCR extraction, rule-based document validation, hybrid forensic tampering detection, consented biometric face verification, watchlist cross-checking, explainable risk scoring, and cryptographically fingerprinted PDF reporting inside a single **human-in-the-loop** screening platform.

| Supported Document Categories | Supported Input Formats | Screening Philosophy |
| :--- | :--- | :--- |
| Passports • Visas • National IDs (incl. Aadhaar profile) • Driving Licences • Permits • Travel Authorizations • Other | `PDF` • `JPG` / `JPEG` • `PNG` (multi-page PDF aware, private storage) | Advisory AI evidence + deterministic rules + mandatory human review for final decisions |

> **Core Principle:** VeriShield AI assists screening officers — it never fabricates probabilities, never converts raw cosine similarity or uncalibrated TruFor outputs into fraud claims, and never silently auto-approves an identity.

---

<a id="system-architecture"></a>

## System Architecture

VeriShield AI is cleanly separated into three independent codebases inside one repository: **`frontend/`** (React 19 officer workspace), **`backend/`** (Django 5.2 REST API & orchestration), and **`ai/`** (framework-agnostic Python ML/CV inference engine).

<p align="center">
  <img
    src="docs/assets/verishield-architecture.jpg"
    alt="VeriShield AI – Layered System Architecture"
    width="100%"
  />
</p>

### Layer Responsibilities

| Layer | Component | Responsibility |
| :--- | :--- | :--- |
| **01 · Client / Presentation** | React 19 + Vite 8 + Vanilla CSS | Officer workspace, 8-step screening flow, authenticated PDF/evidence viewers, analytics dashboards, cases, and watchlist UI. |
| **02 · Backend API** | Django 5.2 + DRF + Simple JWT | 13 modular apps handling auth, immutable audit logging, secure upload, OCR/validation orchestration, forensics, biometrics, watchlist, risk scoring, reports, and analytics. |
| **03 · Independent AI / ML Engine** | Framework-agnostic Python (`/ai`) | Zero Django/React coupling. Hosts TruFor neural manipulation localization, physical-damage assessment, optional CAT-Net v2 adapter, and the YuNet / SFace / MiniFASNetV2 face pipeline. |
| **04 · Data & Private Storage** | MySQL 8 (`verishield_db`) + `private_media/` | Persists structured records, SHA-256 report hashes, and masked watchlist hashes (never raw face embeddings). Binary documents, forensic overlays, and short-lived selfies stay in private storage behind JWT ownership checks. |
| **05 · External Services** | Gmail SMTP (optional in dev) | Branded password-reset email delivery only; gracefully falls back to console/dev links when SMTP credentials are omitted. |

### Cross-Cutting Controls

- **JWT Auth & Object Ownership:** Every protected endpoint enforces Bearer authentication and owner-scoped queries (`401` / `403`).
- **Private Binary Streaming:** Documents, rendered PDF pages, forensic overlays, person thumbnails, and report PDFs stream with `X-Content-Type-Options: nosniff` and `Cache-Control: private, no-store`.
- **PII Masking & Hashing:** Sensitive identifiers (such as Aadhaar and watchlist document numbers) are masked in officer-facing views and logs; watchlist lookups use SHA-256 hashes.
- **Immutable Audit Trail:** Security-relevant events (auth, uploads, inference, officer decisions, report exports) are written to `AuditLog`.

---

<a id="screening-workflow"></a>

## End-to-End 8-Stage Screening Workflow

Every uploaded document moves through a structured, persisted, officer-auditable pipeline:

```mermaid
flowchart LR
    S1["1. Upload Document<br/>MIME + magic bytes"] --> S2["2. Document Preview<br/>Private PDF/image viewer"]
    S2 --> S3["3. OCR Extraction<br/>Multilingual + MRZ"]
    S3 --> S4["4. Document Validation<br/>ICAO rules + cross-checks"]
    S4 --> S5["5. Tampering Detection<br/>7 checks + TruFor AI"]
    S5 --> S6["6. Face Verification<br/>YuNet + SFace + PAD"]
    S6 --> S7["7. Risk Assessment<br/>Explainable v1.1 index"]
    S7 --> S8["8. Screening Report<br/>PDF + JSON + SHA-256"]
```

---

<a id="core-modules"></a>

## Core Modules

### 01 · Multilingual OCR Extraction (`apps/ocr`)
- Hybrid local OCR routing using **RapidOCR / PP-OCR** and **Tesseract 5** with OpenCV preprocessing and **Lingua** script/language identification.
- Preserves **original extracted text**, normalized values, transliteration support, detected scripts (Latin, Devanagari, Gujarati, Arabic, and mixed-script docs), source language, and actual OCR engine confidence.
- Document-specific schemas for **Passports**, **Visas** (including `stay_duration` extraction), **National IDs / Aadhaar** (with Hindi & English label matching and default number masking), **Driving Licences**, **Permits**, and **Travel Authorizations**.
- Spatial bounding-box association for bilingual labels (e.g., `Surname`, `Given Name(s)`, `Date of Issue`, `Sex`, `Nationality`) and full-name composition.

### 02 · Document Validation & Watchlist (`apps/validation`, `apps/watchlist`)
- **ICAO 9303 TD3 MRZ parser** with exact `7-3-1` check-digit verification for document number, date of birth, expiry date, optional data, and composite digit.
- Individual visual-vs-MRZ cross-field checks (passport number, name, DOB, nationality, sex, expiry date) reported without treating discrepancies as confirmed fraud.
- Date-logic validation, nationality normalization, and document-type consistency checks.
- **Database-backed Security Watchlist** storing masked document numbers plus SHA-256 lookup hashes, running exact ID and approximate name matching (`≥ 0.86` advisory threshold) with explicit officer review and audit logging.

### 03 · Forensic Tampering Detection (`apps/forensics`, `ai/src`)
- **7 traditional forensic checks** separated into independent services: Error Level Analysis (`ELA`), metadata inspection, copy-move detection (`ORB`), image integrity/noise, text-region analysis, portrait-region analysis, and stamp/colored-ink analysis.
- **Independent TruFor neural adapter** (`Noiseprint++` + RGB CMX) supporting CPU and automatic CUDA detection, thread-safe locked inference, localization heatmaps, and reliability maps — always labeled as **uncalibrated AI localization evidence**, never fraud probabilities.
- **Region-aware physical-damage layer** distinguishing creases/folds, tears, stains, blur, uneven illumination, and glare from digital manipulation so damaged genuine documents are not automatically flagged as forged.
- **Multi-page simultaneous batch processing** (`run_all: true` or `pages: [1, 2]`) with per-page progress chips and synchronized original-PDF vs overlay viewing.
- Optional `CAT-Net v2` adapter scaffolded cleanly inside `/ai` (kept outside automatic runtime when weights/license constraints apply).

### 04 · Biometric Face Verification (`apps/face_verification`, `ai/face_verification`)
- Independent `/ai` biometric pipeline:
  - **Detection:** `face_detection_yunet_2023mar` (bounding boxes, multi-face rejection on selfies, missing-face handling).
  - **Alignment & Quality:** Landmark alignment, aspect-ratio-preserving crops, blur/exposure/pose checks distinguishing `GOOD`, `DEGRADED (USABLE)`, and `UNUSABLE`.
  - **Embedding & Similarity:** `face_recognition_sface_2021dec` generating 128-D embeddings **in memory only** (never persisted or returned via APIs) compared via raw cosine similarity.
  - **Passive PAD (Advisory):** `minifasnet_v2` single-frame liveness check. Static uploads are always marked **`NOT VERIFIED`** — passive single-frame checks never claim to prove physical presence.
- **Explicit biometric consent gate**, four decoupled officer-facing dimensions (Similarity, Image Quality, Liveness, Officer Decision), configurable calibration state (`threshold_calibrated`), and mandatory officer justification on manual actions (`Approve` / `Escalate` / `Reject`).

### 05 · Explainable Composite Risk Assessment (`apps/risk_assessment`)
- Scoring engine **`verishield-risk-v1.1-provisional`** computes a transparent `[0, 100]` composite risk index exclusively from persisted database records:

| Component | Provisional Weight | Evidence Evaluated |
| :--- | :---: | :--- |
| **Document Validation** | **25%** | MRZ check digits, date validity, expiry, visual-vs-MRZ agreement, document validation rules |
| **OCR & Identity Consistency** | **20%** | Mandatory field presence, classification confidence, extraction quality limitations |
| **Forensic Tampering Analysis** | **35%** | 7 traditional forensic checks, physical-damage separation, uncalibrated TruFor localization (`MEDIUM` / `+24.0` max alone — never auto-`HIGH`) |
| **Biometric Verification** | **20%** | Similarity status, portrait/selfie usability, liveness coverage (check-level coverage e.g. `94.0%` on static unverified selfie), officer review |
| **Total** | **100%** | Missing, unverified, or failed checks never convert to zero-risk evidence |

- **Decoupled Mandatory Review Triggers** (e.g., `RULE_MANDATORY_FORENSIC_REVIEW`) ensure an officer can receive `FORENSIC REVIEW REQUIRED` even when the numerical score sits in the `LOW` band (`0–19.99`).
- **Stale Assessment Detection** flags assessments generated under older scoring rules or superseded module results until recalculated.
- **Provisional Bands:** `LOW` (`0–19.99`) • `MODERATE` (`20–39.99`) • `HIGH` (`40–69.99`) • `CRITICAL` (`70–100`) — explicitly documented as provisional engineering defaults, not statistically calibrated fraud probabilities.

### 06 · Enterprise Screening Reports (`apps/reports`)
- **ReportLab 4.5.1** PDF generator with dynamic filename versioning (`VeriShield_Screening_Report_<CASE>_v<VERSION>.pdf`) and immutable historical report records.
- **Multilingual Unicode rendering** (`NirmalaUI` for Devanagari/Gujarati, `ArialUni` for Arabic/Latin) with RTL Arabic shaping via `arabic_reshaper` + `python-bidi`.
- Embedded semicircular risk gauge, component contribution bar chart, 8-stage pipeline strip (distinguishing traditional forensic checks from uncalibrated AI localization signals), and private forensic overlay thumbnails.
- **Decoupled Decision Terminology:** `Biometric Officer Review Decision` is tracked separately from `Overall Screening Decision` (`PENDING HUMAN REVIEW` until a case-level officer decision is recorded).
- **Cryptographic Integrity:** Every generated PDF records its `pdf_sha256` digest and returns it via the `X-Report-SHA256` HTTP response header.

### 07 · Case Directory, Person Photos & Analytics (`apps/screenings`, `apps/analytics`)
- Unified **`/cases`** directory and database-backed **`CaseDetails`** view with case lifecycle status and audit history.
- Authenticated **Person Photo endpoint** (`GET /api/screenings/<screening_id>/photo/?thumb=1`) with deterministic priority: **Submitted Selfie** → **Detected Document Portrait Crop** → **Neutral UI Placeholder** (`X-Photo-Source` header; never random avatars or cross-case leaks).
- Real SQL-backed dashboard and report analytics (`Recharts`) covering screening volumes, risk distributions, and status breakdowns.

---

<a id="screenshots"></a>

## Screenshots

No static application screenshots are committed to the repository yet. To keep this README 100% authentic, placeholder or fabricated UI mockups are intentionally omitted.

Once real captures are taken from a running instance, place them under `docs/assets/screenshots/` and embed them in this gallery:

| Module View | Planned Asset Path | What It Shows |
| :--- | :--- | :--- |
| **Officer Dashboard** | `docs/assets/screenshots/dashboard.png` | Live screening metrics, risk distribution charts, recent cases |
| **Document Upload & Preview** | `docs/assets/screenshots/upload-preview.png` | Secure intake and authenticated multi-page PDF viewer |
| **OCR Extraction** | `docs/assets/screenshots/ocr-results.png` | Multilingual script detection, structured fields, Visa `stay_duration`, masked Aadhaar |
| **Document Validation** | `docs/assets/screenshots/document-validation.png` | ICAO TD3 MRZ check digits and visual-vs-MRZ cross-validation |
| **Tampering Detection** | `docs/assets/screenshots/tampering-detection.png` | Synchronized original PDF vs forensic overlays, TruFor heatmap, multi-page batch controls |
| **Face Verification** | `docs/assets/screenshots/face-verification.png` | Portrait vs selfie comparison, 4 independent statuses, officer review panel |
| **Risk Assessment** | `docs/assets/screenshots/risk-assessment.png` | Composite risk index, component weights, evidence coverage, review triggers |
| **Screening Report & PDF** | `docs/assets/screenshots/screening-report.png` | Unified 8-stage summary, SHA-256 history, generated enterprise PDF |
| **Cases & Watchlist** | `docs/assets/screenshots/cases-watchlist.png` | DB-backed case directory, person thumbnails, masked watchlist alerts |

---

<a id="tech-stack"></a>

## Technology Stack

| Domain | Technologies & Verified Packages |
| :--- | :--- |
| **Frontend** | React `19.3`, Vite `8.4`, JavaScript (JSX), Vanilla CSS, React Router `7.18`, Axios `1.22`, Recharts `3.11`, Lucide React `1.94`, Oxlint `1.97` |
| **Backend** | Python `3.11+`, Django `5.2`, Django REST Framework `3.15+`, Simple JWT `5.4+`, `django-cors-headers`, `python-dotenv`, `mysqlclient` (`MySQL 8`) |
| **OCR & NLP** | `rapidocr-onnxruntime`, `rapidocr`, `pytesseract` (Tesseract 5), `lingua-language-detector`, `Unidecode`, `pymupdf`, `Pillow`, `opencv-python-headless` |
| **AI / Computer Vision** | PyTorch `2.2+`, `torchvision`, `timm`, `yacs`, NumPy, OpenCV (YuNet, SFace, MiniFASNetV2), TruFor (`Noiseprint++` + RGB CMX), optional CAT-Net v2 adapter |
| **PDF & Multilingual Reporting** | ReportLab `4.2+` (verified `4.5.1`), `arabic-reshaper`, `python-bidi`, Unicode TTF fonts (`NirmalaUI` / `ArialUni`) |

---

<a id="repository-structure"></a>

## Repository Structure

```text
Hack-A-Thorne-/
├── ai/                        # Independent Python AI/ML engine (zero Django/React imports)
│   ├── configs/               # Model & pipeline YAML configs
│   ├── face_verification/     # YuNet detector, alignment, quality, SFace embedder, PAD, pipeline
│   ├── models/                # Local checkpoint directories (weights kept outside Git)
│   ├── scripts/               # download_trufor.py, download_face_models.py, run_local_inference.py
│   ├── src/                   # Adapters, preprocessing, inference, postprocessing, localization
│   ├── tests/                 # Unit tests for face verification & AI adapters
│   └── requirements.txt
├── backend/                   # Django 5.2 REST API & orchestration layer
│   ├── apps/
│   │   ├── accounts/          # Custom User model, JWT auth, profile, branded password reset
│   │   ├── analytics/         # Real SQL aggregations for dashboard & reports
│   │   ├── audit/             # Immutable AuditLog service & API
│   │   ├── core/              # Health check & shared utilities
│   │   ├── documents/         # Secure upload, magic-byte validation, private PDF/image streaming
│   │   ├── face_verification/ # Consent gate, selfie persistence, presentation layer, officer review
│   │   ├── forensics/         # 7 traditional checks + physical damage + TruFor batch adapter
│   │   ├── ocr/               # Multilingual OCR router, classifier, schemas, MRZ extraction
│   │   ├── reports/           # Unified report builder, ReportLab PDF, SHA-256 versioning
│   │   ├── risk_assessment/   # Explainable v1.1 composite scoring & decoupled triggers
│   │   ├── screenings/        # Case lifecycle, enrichment, authenticated person photo endpoint
│   │   ├── validation/        # ICAO 9303 TD3 check digits & cross-field verification
│   │   └── watchlist/         # Masked + SHA-256 hashed watchlist entries & match review
│   ├── config/                # Settings split (base/dev/prod) & root urls.py
│   ├── scripts/               # download_ocr_models.py
│   ├── tests/                 # Django integration & regression test suite
│   ├── .env.example
│   └── requirements.txt
├── frontend/                  # React 19 + Vite 8 officer workspace
│   ├── src/
│   │   ├── pages/             # Login, Dashboard, Cases, Watchlist, 8-step screening pages, Profile
│   │   ├── components/        # Reusable UI, PrivatePersonPhoto, RiskBadge, layouts
│   │   └── services/          # Axios API clients per module
│   ├── .env.example
│   └── package.json
├── docs/
│   └── assets/                # Hero banner & layered system architecture diagram
└── README.md
```

---

<a id="installation"></a>

## Installation & Local Setup

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** & **npm**
- **MySQL 8.x** running locally with a database named `verishield_db`
- **Tesseract 5** (optional fallback/script pack for multilingual OCR)

### 1. Clone the Repository

```powershell
git clone https://github.com/DevNovaOps/Hack-A-Thorne-.git
cd Hack-A-Thorne-
```

### 2. Create the MySQL Database

```sql
CREATE DATABASE verishield_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 3. Configure & Run the Backend (`Django 5.2`)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `backend/.env` with your local values (`.env` is git-ignored — never commit real credentials):

```ini
SECRET_KEY=replace-with-a-secure-random-django-secret-key
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
DJANGO_SETTINGS_MODULE=config.settings.development

DB_NAME=verishield_db
DB_USER=root
DB_PASSWORD=your_mysql_password_here
DB_HOST=localhost
DB_PORT=3306

CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
MAX_DOCUMENT_UPLOAD_SIZE=10485760

# Optional Gmail SMTP (leave blank in dev to use console backend + in-app dev link)
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=True
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=
```

Apply migrations and start the API server:

```powershell
python manage.py migrate
python manage.py runserver 8000
```

### 4. Set Up AI Engine & Local Model Weights (Optional for Full Inference)

Model weights are intentionally excluded from Git and are never auto-downloaded during document screening. Use the repository's own helper scripts when enabling local neural inference:

```powershell
# From repository root (using the same venv or a dedicated AI venv)
pip install -r ai\requirements.txt

# Inspect/download local model assets using repository scripts
python backend\scripts\download_ocr_models.py
python ai\scripts\download_face_models.py
python ai\scripts\download_trufor.py
```

> **Note:** Check each third-party model's license (e.g., TruFor's custom non-commercial academic license) before deploying outside research/hackathon contexts.

### 5. Configure & Run the Frontend (`React 19 + Vite 8`)

Open a second terminal:

```powershell
cd frontend
npm install
Copy-Item .env.example .env
npm run dev
```

Default local endpoints:
- **Frontend UI:** `http://localhost:5173`
- **Backend API:** `http://127.0.0.1:8000/api/`
- **Health Check:** `http://127.0.0.1:8000/api/core/health/`

---

<a id="api-reference"></a>

## API Reference

All routes below are mounted under `/api/` in `backend/config/urls.py`. Protected routes require `Authorization: Bearer <access_token>`.

| Group | Base Path | Key Endpoints |
| :--- | :--- | :--- |
| **Core** | `/api/core/` | `GET health/` |
| **Auth & Profile** | `/api/auth/` | `POST register/`, `POST login/`, `POST logout/`, `POST token/refresh/`, `GET/PATCH me/`, `POST change-password/`, `POST forgot-password/`, `POST reset-password/` |
| **Audit Logs** | `/api/audit/` | `GET logs/` |
| **Documents** | `/api/documents/` | `POST upload/`, `GET /`, `GET/DELETE <uuid:doc_id>/`, `GET <uuid:doc_id>/content/`, `GET <uuid:doc_id>/pages/`, `GET <uuid:doc_id>/pages/<int:page_num>/` |
| **Screenings** | `/api/screenings/` | `GET/POST /`, `GET/PATCH <str:screening_id>/`, `GET <str:screening_id>/photo/` |
| **Cases** | `/api/cases/` | `GET /`, `GET <str:case_id>/` |
| **OCR** | `/api/ocr/` | `POST documents/<uuid:document_id>/process/`, `GET documents/<uuid:document_id>/results/`, `PATCH documents/<uuid:document_id>/fields/`, `GET jobs/<uuid:job_id>/`, `GET jobs/<uuid:job_id>/results/` |
| **Validation** | `/api/validation/` | `POST documents/<uuid:document_id>/validate/`, `GET documents/<uuid:document_id>/results/`, `GET results/<uuid:result_id>/` |
| **Forensics & AI** | `/api/forensics/` | `POST documents/<uuid:document_id>/analyze/`, `GET documents/<uuid:document_id>/results/`, `POST documents/<uuid:document_id>/ai-analyze/` (`run_all` / `pages`), `GET documents/<uuid:document_id>/ai-results/`, `GET analyses/<uuid:analysis_id>/`, `GET analyses/<uuid:analysis_id>/findings/`, `GET analyses/<uuid:analysis_id>/evidence/<str:evidence_key>/`, `GET ai-analyses/<uuid:analysis_id>/`, `GET ai-analyses/<uuid:analysis_id>/evidence/` |
| **Face Verification** | `/api/face-verification/` | `POST screenings/<uuid:screening_id>/verify/`, `GET screenings/<uuid:screening_id>/results/`, `GET <uuid:verification_id>/`, `GET <uuid:verification_id>/selfie/`, `POST <uuid:verification_id>/review/` |
| **Risk Assessment** | `/api/risk-assessment/` | `POST screenings/<uuid:screening_id>/calculate/`, `GET screenings/<uuid:screening_id>/`, `GET <uuid:assessment_id>/`, `GET <uuid:assessment_id>/breakdown/`, `GET <uuid:assessment_id>/findings/`, `POST <uuid:assessment_id>/review/` |
| **Reports** | `/api/reports/` | `GET screenings/<uuid:screening_id>/`, `GET screenings/<uuid:screening_id>/pdf/`, `GET screenings/<uuid:screening_id>/export/`, `GET screenings/<uuid:screening_id>/history/`, `GET <uuid:report_record_id>/download/` |
| **Watchlist** | `/api/watchlist/` | `GET/POST /`, `GET/POST check-screening/<uuid:screening_id>/`, `GET/POST screenings/<uuid:screening_id>/matches/`, `POST matches/<uuid:match_id>/review/`, `POST <str:entry_id>/status/`, `GET/PATCH <str:entry_id>/` |
| **Analytics** | `/api/analytics/` | `GET dashboard/`, `GET reports/` |

---

<a id="security--privacy"></a>

## Security & Privacy

- **Upload Hardening:** Extension allow-list, MIME verification, magic-byte file signature checks, configurable size cap (`MAX_DOCUMENT_UPLOAD_SIZE`), randomized storage filenames, and path-traversal protection.
- **No Public Media Exposure:** Original documents, rendered PDF pages, forensic overlays, submitted selfies, and report PDFs are served only via authenticated, ownership-checked endpoints with `nosniff` and `private, no-store` headers.
- **Biometric Data Minimization:** 128-D facial embeddings are computed and compared **strictly in memory** — raw embeddings are never saved to MySQL, returned in API payloads, or written to logs.
- **Explicit Consent & Human Oversight:** Biometric verification requires explicit consent. Uncalibrated AI outputs and cosine similarities are always labeled clearly; final case decisions require recorded officer action.
- **Secret Hygiene:** Database passwords, JWT signing keys, SMTP app passwords, and model checkpoints are kept strictly out of Git.

---

<a id="testing--verification"></a>

## Testing & Verification

Actual verification runs recorded on this codebase (targeted runs after the latest two feature commits are distinguished explicitly from the prior full regression run):

| Suite / Check | Scope & Commit Context | Result |
| :--- | :--- | :--- |
| **Full Django Backend Regression** | Full test suite run at `6d4d1e3` (prior to `effdffc` & `5c344cc`) | **88 / 88 passed** (`127.663s`) |
| **AI Face Verification Unit Tests** | `ai/tests` (detection, quality, embedding, similarity, PAD, pipeline) | **14 / 14 passed** (`0.163s`) |
| **OCR & Validation Targeted Tests** | `tests.test_ocr_and_validation` (after Visa `stay_duration`, `effdffc`) | **14 / 14 passed** (`48.252s`) |
| **AI Forensic Batch Targeted Tests** | `tests.test_ai_forensics` (after multi-page batching, `5c344cc`) | **3 / 3 passed** (`6.452s`) |
| **Django System & Migration Checks** | `manage.py check` & `makemigrations --check --dry-run` | **0 issues / No changes detected** |
| **Frontend Lint** | `npx oxlint src` | **0 errors** |
| **Frontend Production Build** | `npm run build` (after `5c344cc`) | **Passed** (`981ms`) |

> **Testing Note:** No automated frontend unit or end-to-end (Playwright/Cypress) test suite is currently configured. Full backend regression has not yet been re-executed since the two targeted feature commits (`effdffc` and `5c344cc`).

---

## Why VeriShield AI?

- **End-to-End Coherence:** Connects intake → OCR → validation → forensics → biometrics → watchlist → risk scoring → PDF reporting through persisted database records rather than disconnected demos.
- **Honest, Explainable AI:** Separates physical damage from digital manipulation, traditional checks from uncalibrated neural localization, similarity metrics from liveness, and biometric approval from overall case approval.
- **Clean Modularity:** Framework-agnostic `/ai` engine keeps heavy ML/CV logic isolated from Django orchestration and the React 19 UI.
- **Audit-Ready Evidence:** Every PDF report carries a SHA-256 fingerprint, version history, and immutable audit trail designed for real-world screening accountability.

---

<a id="roadmap"></a>

## Roadmap (Future Enhancements)

The features below are **planned enhancements**, not yet implemented:

- [ ] Empirical threshold & risk-weight calibration on an authorized, labeled identity-verification dataset
- [ ] Active multi-frame challenge–response liveness capture alongside live webcam verification
- [ ] Full CAT-Net v2 weight licensing review & integration as a secondary forensic localization model
- [ ] Async background task queue (Celery / Redis) for high-volume multi-page screening batches
- [ ] Role-based access control (RBAC) for multi-tier officers, supervisors, and auditors
- [ ] Automated frontend component & Playwright end-to-end screening tests
- [ ] Cloud-native encrypted object storage adapter (S3-compatible) with automated retention policies

---

<p align="center">
  <strong>VERISHIELD AI</strong><br />
  <em>"Every document tells a story. VeriShield AI helps verify it."</em><br />
  <strong>Intelligence Behind Every Identity.</strong>
</p>

<p align="center">
  <a href="#overview">Overview</a> •
  <a href="#system-architecture">Architecture</a> •
  <a href="#core-modules">Modules</a> •
  <a href="#installation">Installation</a> •
  <a href="#api-reference">API Reference</a> •
  <a href="#security--privacy">Security</a>
</p>
