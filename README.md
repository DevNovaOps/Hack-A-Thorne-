# VeriShield AI

**PS8 — AI-Based Fake Identity & Document Screening System**

VeriShield AI is an intelligent document screening platform designed to identify potentially fraudulent identity and travel documents (Passports, Visas, National Identity Cards, Driving Licences, Permits, and Travel Authorizations).

---

## Three-Layer Repository Architecture

```text
D:\HackAThrone\
├── ai/        # Independent AI/ML forensic engine (TruFor, CAT-Net adapter, PyTorch, no Django/React)
├── backend/   # Django 5.2 + DRF REST API, MySQL 8, private media storage, OCR, traditional forensics
└── frontend/  # React 19 + Vite + Vanilla CSS officer dashboard
```

- **`ai/`**: Reusable forensic inference engine exposing `BaseForensicModel`, model registry/caching, CUDA/CPU detection, visualization & localization helpers, and standalone tests/CLI. Checkpoints stay outside Git (`ai/models/**/weights/`). See [ai/README.md](ai/README.md).
- **`backend/`**: Auth, private document & PDF page storage, screenings, OCR/validation, traditional Phase 4 forensics, and a thin AI adapter (`apps/forensics/services/ai_engine.py`) persisting versioned `AIForensicAnalysis` records and private heatmaps. See [backend/README.md](backend/README.md).
- **`frontend/`**: Existing React 19 dashboard extended with an **AI Manipulation Detection** section inside Tampering Detection comparing Original Page, AI Manipulation Heatmap, and AI Reliability Map.

---

## Implemented Scope

### Phase 1 — Backend Foundation & Authentication
- Modular **Django 5.2 + DRF** backend (`backend/`) configured for **MySQL 8**.
- Single-role custom `User` model (`apps.accounts.User`, UUID PK, email login).
- **Simple JWT** authentication with access/refresh tokens, rotation, and logout blacklisting.
- Profile management (`GET/PATCH /api/auth/me/`), password complexity validation, change password, and Gmail SMTP forgot/reset password flow.
- Standardized JSON response envelopes (`{ success, message, data | errors }`) and centralized exception handling.

### Phase 2 — Document Management & Secure Screening Foundation
- **Private Document Storage (`apps.documents`)**: Multi-layer upload validation (10 MB max, extension + magic bytes + Pillow check), randomized UUID paths under `PRIVATE_MEDIA_ROOT` (`backend/private_media/`), ownership enforcement, and authenticated private streaming (`/api/documents/{id}/content/`).
- **Screening Cases (`apps.screenings`)**: `Screening` model linking an authenticated user and an owned `Document`, with status tracking (`PENDING`, `QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED`).

### Phase 3 — OCR Extraction, Document Intelligence & Validation
- **OCR Engine (`apps.ocr`)**:
  - **RapidOCR (`rapidocr-onnxruntime` 1.4.4, PaddleOCR PP-OCRv4 ONNX)** + **OpenCV (`opencv-python-headless`)** + **PyMuPDF (`pymupdf`)** + **Pillow**.
  - Supports JPEG, JPG, PNG, and multi-page PDF documents (200 DPI rendering, up to `OCR_MAX_PAGES=10`).
  - Non-destructive OpenCV preprocessing (resizing, mild deskewing, bilateral denoising, LAB CLAHE contrast enhancement, adaptive thresholding fallback) with processed outputs saved separately under `PRIVATE_MEDIA_ROOT/processed/<job_id>/`.
  - Document-type-specific field extraction schemas (`PASSPORT`, `VISA`, `NATIONAL_ID`, `DRIVING_LICENSE`, `PERMIT`, `TRAVEL_AUTHORIZATION`, `OTHER`), retaining `confidence`, `source_page`, `bounding_box`, and distinguishing `EXTRACTED`, `NOT_DETECTED`, `UNREADABLE`, and `REQUIRES_REVIEW`.
  - Dedicated **ICAO 9303 MRZ Parser** (`TD3` 2×44 passports, `TD1` 3×30 ID cards, `MRV-A`/`MRV-B` visas) with mod-10 weighted check-digit verification.
  - OCR-driven document classifier with explicit `NEEDS_REVIEW` threshold.
- **Deterministic Validation Engine (`apps.validation`)**:
  - Evaluates mandatory fields, flexible calendar date parsing & expiry, chronology consistency, document number format, MRZ check digits, visual-vs-MRZ cross-field consistency, and extraction quality (`PASS`, `FAIL`, `WARNING`, `NEEDS_REVIEW`, `NOT_APPLICABLE`).
- **Live MySQL Dashboard & Analytics (`apps.analytics`)**:
  - Real MySQL aggregations for uploaded documents, screening statuses, validation outcomes, document-type distributions, and average OCR confidence (`/api/analytics/dashboard/`, `/api/analytics/reports/`).
- **Production Mock Data Removal (`frontend/`)**:
  - Steps 1–5 (Upload, Preview, OCR Results, Document Validation, Tampering Detection), Dashboard, Screening History, Case Details, Analytics, and Officer Profile use live Django + MySQL data with zero mock fallbacks.
  - Steps 6–8 (Face Verification, AI Risk Assessment, Automated Final Report) transparently indicate they are scheduled for Phase 5+.

### Phase 4 — Document Tampering Detection & Forensic Analysis
- **Modular Forensic Engine (`apps.forensics`)**:
  - **Error Level Analysis (`ela.py`)**: Controlled JPEG recompression diff + amplified Inferno heatmap (`PRIVATE_MEDIA_ROOT/forensics/<analysis_id>/ela_heatmap.png`) with median/MAD outlier detection. Explicitly reports `NOT_APPLICABLE` for PNG and PDF files instead of fabricating scores.
  - **Metadata Inspection (`metadata.py`)**: Pillow EXIF/ICC + PyMuPDF PDF inspection (`%%EOF` incremental updates, creator/producer, date consistency) with optional `exiftool` integration. Missing metadata is treated as `UNKNOWN`, not suspicious by default.
  - **Copy-Move Detection (`copy_move.py`)**: ORB keypoint matching + Hamming ratio filtering + translation-vector clustering with repetitive background/template suppression.
  - **Image Integrity (`image_integrity.py`)**: Local noise MAD variance mapping, Viridis heatmap, and 8×8 JPEG blockiness ratio detection; records `source_type` (`pdf_rendered_page` vs `original_image`) and `page_num`.
  - **OCR-Coupled Text Analysis (`text_analysis.py`)**: Compares sharpness, noise MAD, and ELA deltas across persisted OCR text boxes (no PII/text stored inside findings).
  - **Portrait Localization (`portrait_analysis.py`)**: Preliminary face/portrait region localization (`OpenCV-YCrCbPortraitRegion` fallback on headless builds lacking `CascadeClassifier`). Does not perform face identity matching (Phase 5).
  - **Stamp & Ink Analysis (`stamp_analysis.py`)**: Separate red and blue/violet HSV segmentation with heuristic `region_classification` (`stamp_candidate`, `handwritten_ink_or_signature`, `colored_artwork_or_banner`, `other_colored_region`) for manual review (no cryptographic seal verification).
- **Synchronized PDF Original Document Viewer**:
  - Authenticated server-side `PyMuPDF` page rendering (`GET /api/documents/{id}/pages/` and `GET /api/documents/{id}/pages/{page_num}/`) matched to forensic overlay resolution (`dpi=180` + `FORENSICS_MAX_IMAGE_DIM=2200`) for **0.0 px coordinate drift**.
  - Strict per-page lookup (`GET /api/forensics/documents/{id}/results/?page=<n>`) ensures overlays from another page are never displayed on unanalyzed pages.
  - Responsive dual-panel viewer with `Prev` / `Next` / `Page X of Y`, `Zoom Out` / `Zoom In` / `Fit to Panel` (`50%–250%`), independent scrollable findings panel, structured metadata modal, and blob URL cleanup.
- **Private Evidence Streaming**: Authenticated, ownership-enforced streaming (`/api/forensics/analyses/{id}/evidence/{key}/`) with `nosniff` and `private, no-store` headers; original uploaded files are never overwritten.
- **Evidence-Based Statuses**: `NO_ANOMALY_DETECTED`, `POTENTIAL_ANOMALY`, `NEEDS_REVIEW`, `ANALYSIS_FAILED`, `NOT_APPLICABLE` — no random or artificial fraud probability scores.

### Phase 5 — AI-Powered Face Verification
- **Independent Biometric Engine (`ai/face_verification/`)**:
  - **OpenCV Zoo YuNet (`2023mar`, MIT)** face detection + 5-point landmarks (`bbox` + multi-face rejection).
  - **OpenCV Zoo SFace (`2021dec`, Apache 2.0)** landmark alignment + in-memory 128-D deep embeddings + raw cosine similarity (`NOT` a percentage probability of identity).
  - **Silent-Face `MiniFASNetV2` (`2.7_80x80`, Apache 2.0)** passive presentation-attack detection (runs only for live camera captures; static uploads strictly return `LIVENESS_NOT_VERIFIED`).
  - Uncalibrated threshold guardrail defaults to `INCONCLUSIVE` until evaluated on an authorized ID-to-selfie corpus.
- **Backend (`apps/face_verification/`)**: Explicit biometric consent check, ownership-enforced APIs, zero raw embeddings persisted or logged, short-lived private selfie storage with `purge_expired_selfies()` retention cleanup (`FACE_SELFIE_RETENTION_HOURS=24`), and explicit human officer review endpoint.
- **Frontend (`FaceVerification.jsx`)**: Real consent gate, camera permission + frame capture (`getUserMedia`), upload fallback, PDF page portrait preview with bounding box, real processing stages, honest uncalibrated cosine similarity readout, and officer review controls.

---

## Quick Start (Windows PowerShell)

### 1. MySQL Database Setup

```sql
CREATE DATABASE verishield_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

### 2. Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Run migrations and start the backend:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py runserver 8000
```

### 3. Frontend Setup

```powershell
cd frontend
npm install
copy .env.example .env
npm run dev
```

Open `http://localhost:5173`.

---

## Testing (Windows PowerShell)

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py test tests -v 2
```

```powershell
cd frontend
npm run lint
npm run build
```
