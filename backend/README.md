# VeriShield AI — Backend Guide

Modular Django 5.2 + Django REST Framework backend powered by MySQL and Simple JWT.

## Architecture Decisions

1. **Split Settings (`config/settings/`)**: `base.py`, `development.py`, and `production.py` separate shared configuration from environment-specific security and email settings.
2. **Single-Role Custom User (`apps.accounts.User`)**: Uses UUID primary keys and `email` as `USERNAME_FIELD`. Application-level RBAC is intentionally omitted so every authenticated officer shares uniform permissions.
3. **Standardized API Envelope (`common.responses` & `common.exceptions`)**: Every success and error response follows `{ "success": bool, "message": str, "data" | "errors": obj }`.
4. **Extensible Audit Trail (`apps.audit.AuditLog`)**: Records authentication and profile events while stripping sensitive fields (`password`, `token`, `access`, `refresh`, `secret`, `authorization`).

## Installation (Windows)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Update `.env` with your MySQL credentials, then:

```powershell
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo_officer
.\.venv\Scripts\python.exe manage.py runserver 8000
```

See [docs/API.md](docs/API.md) for endpoint contracts.
