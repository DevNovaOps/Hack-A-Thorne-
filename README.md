# VeriShield AI

**PS8 — AI-Based Fake Identity & Document Screening System**

VeriShield AI is an intelligent document screening platform designed to identify potentially fraudulent identity and travel documents (Passports, Visas, National Identity Cards, Driving Licences, Permits, and Travel Authorizations).

---

## Phase 1 Scope (Implemented)

- **Modular Django 5.2 + DRF Backend** (`backend/`) configured for **MySQL**.
- **Single-User-Type Custom User Model** (`apps.accounts.User`) with UUID primary keys and email-based authentication (no RBAC / multi-role complexity).
- **JWT Authentication** via `djangorestframework-simplejwt` with token rotation and refresh token blacklisting on logout.
- **Profile & Password Management** (`GET/PATCH /api/auth/me/`, change password, forgot password, time-limited password reset).
- **Standardized JSON API Responses & Centralized Error Handling** (`{ success, message, data }` / `{ success, message, errors }`).
- **Extensible Audit Logging Foundation** (`apps.audit.AuditLog`) with automatic redaction of sensitive keys.
- **React 19 + Vite Frontend Integration** (`frontend/`) preserving the existing UI, Vanilla CSS, and screening/dashboard mock workflows while switching authentication to the live Django API.

> Note: AI screening modules (OCR, tampering detection, face verification, risk scoring) are scheduled for subsequent phases.

---

## Repository Structure

```text
HackAThrone/
├── backend/                  # Django 5.2 + DRF + Simple JWT + MySQL API
│   ├── config/               # Split settings (base, development, production) & URLs
│   ├── apps/
│   │   ├── accounts/         # Custom User model, JWT auth, profile, password flows
│   │   ├── audit/            # Extensible AuditLog model & sanitized logger
│   │   └── core/             # Health check endpoint
│   ├── common/               # Standardized responses, exception handler, throttling, utils
│   ├── tests/                # Automated API, CORS, DB, and audit tests
│   ├── docs/API.md           # REST API contract documentation
│   ├── .env.example          # Environment variable template
│   └── requirements.txt
└── frontend/                 # React 19 + Vite + Vanilla CSS application
    ├── src/
    │   ├── context/          # AuthContext, ScreeningContext, ThemeContext
    │   ├── services/         # Axios instance, authService, and mock-data Phase 2+ services
    │   ├── pages/            # Public, Auth, Dashboard, Screening, Analytics, Profile
    │   └── routes/           # AppRoutes & ProtectedRoute
    └── .env.example
```

---

## Quick Start (Windows PowerShell)

### 1. MySQL Database Setup

Open MySQL CLI or MySQL Workbench and create the database:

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

Edit `backend\.env` with your `SECRET_KEY` and MySQL credentials (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`).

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
.\.venv\Scripts\python.exe manage.py test tests
```

### Frontend Lint & Build

```powershell
cd frontend
npm run lint
npm run build
```

---

## Browser Token Storage & Security Trade-Offs

- The React client currently stores the JWT `access` and `refresh` tokens in `sessionStorage` (and additionally `localStorage` when "Remember me" is checked) and sends `Authorization: Bearer <access>` headers via Axios.
- **Trade-off:** Web storage keeps the integration stateless and compatible with cross-origin local development (`5173` → `8000`), but tokens stored in JS-accessible storage are readable if an XSS vulnerability exists.
- **Mitigations applied:** Short-lived access tokens (30 min), refresh token rotation with server-side blacklisting (`BLACKLIST_AFTER_ROTATION = True`), logout token revocation, strict CORS allowlisting, and password/token redaction in audit logs. In production hardening, moving refresh tokens to `HttpOnly; Secure; SameSite=Lax` cookies is recommended.
