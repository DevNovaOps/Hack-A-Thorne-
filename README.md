# VeriShield AI

**PS8 — AI-Based Fake Identity & Document Screening System**

VeriShield AI is an intelligent document screening platform designed to identify potentially fraudulent identity and travel documents (Passports, Visas, National Identity Cards, Driving Licences, Permits, and Travel Authorizations).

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
  - Steps 1–4 (Upload, Preview, OCR Results, Document Validation), Dashboard, Screening History, Case Details, Analytics, and Officer Profile use live Django + MySQL data with zero mock fallbacks.
  - Steps 5–8 (Tampering Detection, Face Verification, AI Risk Assessment, Automated Final Report) transparently indicate they are scheduled for Phase 4+.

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
