# PS13 Backend API Documentation

**Version:** `0.1.0`  
**Base URL:** `http://127.0.0.1:8000`  
**Interactive Docs:**
- Swagger UI: `/api/docs/`
- ReDoc: `/api/redoc/`
- OpenAPI 3 Schema (YAML/JSON): `/api/schema/`

---

## Authentication Model

All protected endpoints use **JWT Bearer authentication**:

```http
Authorization: Bearer <access_token>
```

### Supported User Roles

| Role | Description | Self-Registration Allowed |
|---|---|---|
| `ADMIN` | Platform administrator | No (via `createsuperuser` / admin provisioning) |
| `GOVERNMENT` | Government / policy & district planner | No (admin-provisioned) |
| `INSTITUTE` | Training institute / ITI / polytechnic | Yes |
| `EMPLOYER` | Industry employer / hiring partner | Yes |
| `TRAINER` | Course instructor / assessor | Yes |
| `STUDENT` | Learner / trainee / job candidate | Yes |

---

## Endpoints

### 1. System Health Check

- **URL:** `GET /api/v1/health/`
- **Auth:** Public (`AllowAny`)
- **Response (`200 OK`):**

```json
{
  "status": "ok",
  "database": "connected"
}
```

- **Response (`503 Service Unavailable`):** Returned if the database connection fails.

---

### 2. Register User

- **URL:** `POST /api/v1/auth/register/`
- **Auth:** Public (`AllowAny`)
- **Request Body:**

```json
{
  "email": "student@example.com",
  "full_name": "Aarav Sharma",
  "phone_number": "+919876543210",
  "role": "STUDENT",
  "password": "StrongPassword123!",
  "password_confirm": "StrongPassword123!"
}
```

- **Allowed `role` values:** `STUDENT`, `TRAINER`, `EMPLOYER`, `INSTITUTE`.
- **Response (`201 Created`):**

```json
{
  "user": {
    "id": 1,
    "email": "student@example.com",
    "full_name": "Aarav Sharma",
    "phone_number": "+919876543210",
    "role": "STUDENT",
    "is_verified": false,
    "created_at": "2026-12-16T09:00:00Z",
    "updated_at": "2026-12-16T09:00:00Z"
  },
  "tokens": {
    "refresh": "<jwt_refresh_token>",
    "access": "<jwt_access_token>"
  }
}
```

---

### 3. Login (Obtain JWT Tokens)

- **URL:** `POST /api/v1/auth/login/`
- **Auth:** Public (`AllowAny`)
- **Request Body:**

```json
{
  "email": "student@example.com",
  "password": "StrongPassword123!"
}
```

- **Response (`200 OK`):**

```json
{
  "refresh": "<jwt_refresh_token>",
  "access": "<jwt_access_token>",
  "user": {
    "id": 1,
    "email": "student@example.com",
    "full_name": "Aarav Sharma",
    "phone_number": "+919876543210",
    "role": "STUDENT",
    "is_verified": false,
    "created_at": "2026-12-16T09:00:00Z",
    "updated_at": "2026-12-16T09:00:00Z"
  }
}
```

---

### 4. Refresh Access Token

- **URL:** `POST /api/v1/auth/token/refresh/`
- **Auth:** Public (`AllowAny`)
- **Note:** Refresh token rotation and blacklisting are enabled. Calling refresh returns a new `access` token and rotates the `refresh` token, blacklisting the previous one.
- **Request Body:**

```json
{
  "refresh": "<jwt_refresh_token>"
}
```

- **Response (`200 OK`):**

```json
{
  "access": "<new_jwt_access_token>",
  "refresh": "<new_jwt_refresh_token>"
}
```

---

### 5. Get Current User Profile

- **URL:** `GET /api/v1/auth/profile/`
- **Auth:** `Bearer <access_token>`
- **Response (`200 OK`):**

```json
{
  "id": 1,
  "email": "student@example.com",
  "full_name": "Aarav Sharma",
  "phone_number": "+919876543210",
  "role": "STUDENT",
  "is_verified": false,
  "created_at": "2026-12-16T09:00:00Z",
  "updated_at": "2026-12-16T09:00:00Z"
}
```

---

### 6. Update Current User Profile

- **URL:** `PATCH /api/v1/auth/profile/`
- **Auth:** `Bearer <access_token>`
- **Request Body:** Only `full_name` and `phone_number` are updatable (`role`, `email`, and `is_verified` are read-only).

```json
{
  "full_name": "Aarav K. Sharma",
  "phone_number": "+919876543211"
}
```

- **Response (`200 OK`):** Updated user object.

---

### 7. Logout (Blacklist Refresh Token)

- **URL:** `POST /api/v1/auth/logout/`
- **Auth:** `Bearer <access_token>`
- **Request Body:**

```json
{
  "refresh": "<jwt_refresh_token>"
}
```

- **Response (`200 OK`):**

```json
{
  "detail": "Successfully logged out."
}
```

---

## Role-Based Permissions Reference

Reusable DRF permission classes live in `apps/accounts/permissions.py`:

- `IsAdmin`, `IsGovernment`, `IsInstitute`, `IsEmployer`, `IsTrainer`, `IsStudent`
- `IsAdminOrGovernment`
- `RoleBasedPermission` (reads `view.allowed_roles`)
- `require_roles(*roles)` helper for composing custom role combinations
- `IsOwnerOrAdmin` for object-level ownership checks

---

## Domain Schema Status (Phase 2)

Core normalized database models have been implemented for:
- `locations` (`State`, `District`)
- `industries` (`Industry`, `JobRole`)
- `skills` (`SkillCategory`, `Skill`)
- `employers` (`EmployerProfile`)
- `institutions` (`Institution`)
- `students` (`StudentProfile`, `StudentSkill`)
- `courses` (`Course`, `CourseSkill`)
- `labour_market` (`JobPosting`, `JobRequiredSkill`)

See [DATABASE_SCHEMA.md](DATABASE_SCHEMA.md) for the complete entity-relationship specification. CRUD and analytics API endpoints for these domain models will be added in Phase 3.
