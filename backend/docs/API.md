# VeriShield AI — Phase 1 REST API Documentation

Base URL: `http://127.0.0.1:8000/api`

## Standard Response Envelopes

### Success
```json
{
  "success": true,
  "message": "Login successful",
  "data": {}
}
```

### Error
```json
{
  "success": false,
  "message": "Invalid credentials",
  "errors": {}
}
```

---

## Endpoints

### System
- `GET /api/core/health/` (Public) — Checks API and MySQL database connectivity.

### Authentication & Profile
- `POST /api/auth/register/` (Public, throttled)
  - Body: `{ "full_name", "email", "password", "confirm_password" }`
  - Returns `201 Created` with `{ access, refresh, user }`.
- `POST /api/auth/login/` (Public, throttled)
  - Body: `{ "email", "password" }`
  - Returns `200 OK` with `{ access, refresh, user }` or `401 Unauthorized`.
- `POST /api/auth/token/refresh/` (Public, throttled)
  - Body: `{ "refresh" }`
  - Returns `200 OK` with `{ access, refresh }`.
- `POST /api/auth/logout/` (Bearer JWT required)
  - Body: `{ "refresh" }`
  - Blacklists the refresh token and returns `200 OK`.
- `GET /api/auth/me/` (Bearer JWT required)
  - Returns `{ user }`.
- `PATCH /api/auth/me/` (Bearer JWT required)
  - Body (partial): `{ "full_name", "checkpoint", "designation", "badge_number" }`
  - Returns updated `{ user }`.

### Password Management
- `POST /api/auth/change-password/` (Bearer JWT required)
  - Body: `{ "current_password", "new_password", "confirm_password" }`
- `POST /api/auth/forgot-password/` (Public, throttled)
  - Body: `{ "email" }`
  - Dispatches time-limited reset link (logged to console in development).
- `POST /api/auth/reset-password/` (Public, throttled)
  - Body: `{ "uid", "token", "new_password", "confirm_password" }`

### Audit
- `GET /api/audit/logs/` (Bearer JWT required)
  - Returns the authenticated user's recent security audit log entries.
