# VeriShield AI — Backend Guide

Modular Django 5.2 + Django REST Framework backend powered by MySQL and Simple JWT.

## Architecture Decisions

1. **Split Settings (`config/settings/`)**: `base.py`, `development.py`, and `production.py` separate shared configuration from environment-specific security and email settings.
2. **Single-Role Custom User (`apps.accounts.User`)**: Uses UUID primary keys and `email` as `USERNAME_FIELD`. Application-level RBAC is intentionally omitted so every authenticated officer shares uniform permissions.
3. **Private Document Storage (`apps.documents.storage.PrivateDocumentStorage`)**: Stores uploads in `PRIVATE_MEDIA_ROOT` (`backend/private_media/`) outside public static/media routes under randomized UUID paths (`documents/<user_id>/<YYYY>/<MM>/<uuid>.<ext>`), preventing directory traversal and unauthenticated access.
4. **Multi-Layer Upload Validation (`apps.documents.validators`)**: Validates upload size (`MAX_DOCUMENT_UPLOAD_SIZE`, default 10 MB), extension allowlist (`.pdf`, `.jpg`, `.jpeg`, `.png`), magic-byte signatures, and Pillow image integrity instead of trusting client MIME headers.
5. **Screening Lifecycle (`apps.screenings.Screening`)**: Links an owned `Document` to a unique `case_number` with statuses `PENDING`, `QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED` and nullable `risk_score` for Phase 3+ AI scoring.
6. **Standardized API Envelope (`common.responses` & `common.exceptions`)**: Every success and error response follows `{ "success": bool, "message": str, "data" | "errors": obj }`.
7. **Extensible Audit Trail (`apps.audit.AuditLog`)**: Records authentication, document, and screening events while redacting sensitive fields.

## Supported File Formats & Upload Limits

- **Formats**: PDF (`%PDF-`), JPEG (`\xFF\xD8\xFF`), PNG (`\x89PNG\r\n\x1a\n`).
- **Max Size**: `MAX_DOCUMENT_UPLOAD_SIZE` (default `10485760` bytes = 10 MB).
- **Rate Limit**: `20/minute` per authenticated user on `POST /api/documents/upload/`.

## Installation & Testing (Windows)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
.\.venv\Scripts\python.exe manage.py migrate
.\.venv\Scripts\python.exe manage.py seed_demo_officer
.\.venv\Scripts\python.exe manage.py test tests -v 2
.\.venv\Scripts\python.exe manage.py runserver 8000
```

See [docs/API.md](docs/API.md) for complete REST API documentation.
