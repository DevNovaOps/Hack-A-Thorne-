# VeriShield AI — REST API Documentation (Phase 1 & Phase 2)

Base URL: `http://127.0.0.1:8000/api`

## Standard Response Envelopes

### Success
```json
{
  "success": true,
  "message": "Operation successful",
  "data": {}
}
```

### Error
```json
{
  "success": false,
  "message": "Error summary",
  "errors": {}
}
```

---

## System & Authentication (Phase 1)

- `GET /api/core/health/` (Public) — Checks API and MySQL connectivity.
- `POST /api/auth/register/` (Public, throttled) — `{ full_name, email, password, confirm_password, badge_number? }` → `201` `{ access, refresh, user }`.
- `POST /api/auth/login/` (Public, throttled) — `{ email, password }` → `200` `{ access, refresh, user }`.
- `POST /api/auth/token/refresh/` (Public, throttled) — `{ refresh }` → `200` `{ access, refresh }`.
- `POST /api/auth/logout/` (Bearer JWT) — `{ refresh }` → blacklists refresh token.
- `GET /api/auth/me/` (Bearer JWT) — Returns `{ user }`.
- `PATCH /api/auth/me/` (Bearer JWT) — `{ full_name?, checkpoint?, designation?, badge_number? }` → `{ user }`.
- `POST /api/auth/change-password/` (Bearer JWT) — `{ current_password, new_password, confirm_password }`.
- `POST /api/auth/forgot-password/` (Public, throttled) — `{ email }`.
- `POST /api/auth/reset-password/` (Public, throttled) — `{ uid, token, new_password, confirm_password }`.
- `GET /api/audit/logs/` (Bearer JWT) — Authenticated user's security & screening audit logs.

---

## Document Management (Phase 2 — Bearer JWT Required)

### Upload Document
- **`POST /api/documents/upload/`** (`multipart/form-data`, throttled `20/min`)
  - Fields: `document` (file: `.pdf`, `.jpg`, `.jpeg`, `.png`, max 10 MB), `document_type` (`PASSPORT`, `VISA`, `NATIONAL_ID`, `DRIVING_LICENSE`, `PERMIT`, `TRAVEL_AUTHORIZATION`, `OTHER`), `document_number` (optional).
  - Validates extension, size, magic bytes, and Pillow image integrity; stores under randomized UUID path in `PRIVATE_MEDIA_ROOT`.
  - Records `DOCUMENT_UPLOADED` audit event.
  - Returns `201 Created` with `{ document }`.

### List & Retrieve Documents
- **`GET /api/documents/`** — Lists documents owned by `request.user` (optional `?document_type=PASSPORT`).
- **`GET /api/documents/{id}/`** — Returns metadata for a single owned document (`403` if owned by another user).
- **`GET /api/documents/{id}/content/`** — Streams private file bytes strictly to the authenticated owner (`X-Content-Type-Options: nosniff`, `Cache-Control: private, no-store`).

### Delete Document
- **`DELETE /api/documents/{id}/`** — Deletes document metadata and private stored file (`409 Conflict` if referenced by a screening case). Records `DOCUMENT_DELETED` audit event.

---

## Screening & Case Management (Phase 2 — Bearer JWT Required)

### Screenings
- **`POST /api/screenings/`**
  - Body: `{ "document_id": "<uuid>", "case_number?": "SCR-...", "screening_type?": "...", "remarks?": "..." }`
  - Enforces document ownership (`403` if owned by another user) and prevents duplicate active screenings (`PENDING`, `QUEUED`, `PROCESSING`) on the same document.
  - Records `SCREENING_CREATED` audit event.
  - Returns `201 Created` with `{ screening }`.
- **`GET /api/screenings/`** — Lists authenticated user's screening cases (optional `?status=PENDING`).
- **`GET /api/screenings/{id}/`** — Retrieves a screening by UUID or `case_number` (ownership enforced).
- **`PATCH /api/screenings/{id}/`** — Updates `screening_status` (`PENDING`, `QUEUED`, `PROCESSING`, `COMPLETED`, `FAILED`) and/or `remarks`. Records `SCREENING_STATUS_UPDATED`.

### Cases
- **`GET /api/cases/`** — Lists authenticated user's screening cases with nested document metadata.
- **`GET /api/cases/{id}/`** — Retrieves a single owned case by UUID or `case_number`.

---

## Database Schema Summary (Phase 2)

- **`documents`**: `id (UUID PK)`, `user_id (FK -> users.id)`, `document_type`, `original_filename`, `stored_filename (unique)`, `file_path (unique)`, `file_size (CHECK > 0)`, `mime_type`, `document_number (nullable)`, `upload_status`, `created_at`, `updated_at`.
- **`screenings`**: `id (UUID PK)`, `case_number (unique)`, `user_id (FK -> users.id)`, `document_id (FK -> documents.id, PROTECT)`, `screening_type`, `remarks`, `screening_status`, `risk_score (nullable)`, `created_at`, `updated_at`.
