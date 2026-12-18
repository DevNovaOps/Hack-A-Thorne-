# VeriShield AI

**PS8 — AI-Based Fake Identity & Document Screening System**

VeriShield AI is an intelligent document screening platform designed to identify potentially fraudulent identity and travel documents (Passports, Visas, National Identity Cards, Driving Licences, Permits, and Travel Authorizations).

---

## Implemented Scope

### Phase 1 — Backend Foundation & Authentication
- Modular **Django 5.2 + DRF** backend (`backend/`) configured for **MySQL**.
- Single-role custom `User` model (`apps.accounts.User`, UUID primary key, email login).
- **Simple JWT** authentication with access/refresh tokens, rotation, and logout blacklisting.
- Officer profile (`GET/PATCH /api/auth/me/`), password complexity validation, change password, and Gmail SMTP forgot/reset password flow.
- Standardized JSON response envelopes (`{ success, message, data | errors }`) and centralized exception handling.

### Phase 2 — Document Management & Secure Screening Foundation
- **Private Document Management (`apps.documents`)**:
  - `Document` model (`documents` table) supporting `PASSPORT`, `VISA`, `NATIONAL_ID`, `DRIVING_LICENSE`, `PERMIT`, `TRAVEL_AUTHORIZATION`, and `OTHER`.
  - Multi-layer upload security: configurable max upload size (`10 MB` default), extension whitelist (`.pdf`, `.jpg`, `.jpeg`, `.png`), magic-byte signature validation, Pillow structural image verification, randomized UUID filenames, and path-traversal protection.
  - Private local storage (`PRIVATE_MEDIA_ROOT`, outside public `/media/`) streamed strictly via authenticated, ownership-verified `GET /api/documents/{id}/content/` with `X-Content-Type-Options: nosniff`.
- **Screening & Case Management (`apps.screenings`)**:
  - `Screening` model (`screenings` table) linking an authenticated user and an owned `Document`, with status tracking (`PENDING`, `QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED`) and nullable `risk_score`.
  - REST APIs for creating, listing, updating screenings and retrieving cases (`/api/screenings/`, `/api/cases/`).
- **Audit Logging (`apps.audit`)**:
  - Tracks `DOCUMENT_UPLOADED`, `DOCUMENT_DELETED`, `SCREENING_CREATED`, `SCREENING_STATUS_UPDATED`, and auth events with recursive secret redaction.
- **React 19 + Vite Integration (`frontend/`)**:
  - Connected `NewScreening`, `DocumentPreview`, `ScreeningHistory`, `CaseDetails`, and `Dashboard` to live Django APIs (`VITE_USE_MOCK_DOCS_SCREENINGS=false`) while keeping Phase 3+ analytics and AI modules on mock data (`VITE_USE_MOCK_DATA=true`).

> Note: Actual OCR extraction, tampering detection, face verification, and AI risk scoring are scheduled for Phase 3+.

---

## Repository Structure

```text
HackAThrone/
├── backend/                  # Django 5.2 + DRF + Simple JWT + MySQL API
│   ├── config/               # Split settings (base, development, production) & URLs
│   ├── apps/
│   │   ├── accounts/         # Custom User model, JWT auth, profile, password flows, email templates
│   │   ├── audit/            # Extensible AuditLog model & sanitized logger
│   │   ├── core/             # Health check endpoint
│   │   ├── documents/        # Document model, private storage, multi-layer validators, upload/stream APIs
│   │   └── screenings/       # Screening model, screening & case management APIs
│   ├── common/               # Standardized responses, exception handler, throttling, utils
│   ├── private_media/        # Private document storage root (gitignored)
│   ├── tests/                # Automated API, security, CORS, DB, and audit tests
│   ├── docs/API.md           # REST API contract documentation
│   ├── .env.example          # Environment variable template
│   └── requirements.txt
└── frontend/                 # React 19 + Vite + Vanilla CSS application
    ├── src/
    │   ├── context/          # AuthContext, ScreeningContext, ThemeContext
    │   ├── services/         # Axios instance, authService, documentService, screeningService, caseService
    │   ├── pages/            # Public, Auth, Dashboard, Screening, Analytics, Profile
    │   └── routes/           # AppRoutes & ProtectedRoute
    └── .env.example
```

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

Edit `backend\.env` with your `SECRET_KEY`, MySQL credentials (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`), and optional SMTP settings.

Run migrations, seed the optional demo officer, and start the server:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo_officer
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

### Backend Tests (Django + MySQL)

```powershell
cd backend
.\.venv\Scripts\python.exe manage.py test tests -v 2
```

### Frontend Lint & Build

```powershell
cd frontend
npm run lint
npm run build
```
