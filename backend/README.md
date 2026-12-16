# PS13 – Skill Development & Industry Alignment Platform (Backend)

Modular Django REST Framework + MySQL backend and independent Python AI/ML engine for **PS13 – Skill Development & Industry Alignment Platform**.

---

## Architecture Overview

```text
backend/
├── config/                  # Django project configuration & split settings
│   ├── settings/
│   │   ├── base.py          # Core settings, MySQL, DRF, JWT, CORS, OpenAPI
│   │   ├── development.py   # Local development overrides
│   │   └── production.py    # Production security hardening
│   ├── urls.py              # Root URL routing, health check, Swagger/ReDoc
│   ├── wsgi.py
│   └── asgi.py
├── apps/                    # Modular Django apps (business logic in services.py)
│   ├── accounts/            # Custom User model, RBAC permissions, JWT auth APIs
│   ├── locations/           # State and District geographic models
│   ├── students/            # StudentProfile and StudentSkill models
│   ├── institutions/        # Institution catalog and verification models
│   ├── employers/           # EmployerProfile models
│   ├── industries/          # Industry and JobRole models
│   ├── skills/              # SkillCategory and Skill taxonomy models
│   ├── labour_market/       # JobPosting (with provenance) and JobRequiredSkill
│   ├── courses/             # Course and CourseSkill models
│   ├── curriculum/
│   ├── training/
│   ├── analytics/
│   ├── recommendations/
│   └── planning/
├── ai_engine/               # Independent AI/ML packages (no Django dependencies)
│   ├── data_collection/
│   ├── data_processing/
│   ├── skill_extraction/
│   ├── skill_gap_analysis/
│   ├── curriculum_analysis/
│   ├── demand_prediction/
│   ├── course_recommendation/
│   └── district_planning/
├── docs/
│   ├── API.md               # Endpoint reference
│   └── DATABASE_SCHEMA.md   # Normalized MySQL schema & ER documentation
├── manage.py
├── requirements.txt
└── .env.example
```

### Design Principles

- **Strict separation of concerns:** API views stay thin and delegate business logic to service modules (`services.py`).
- **Framework-independent AI engine:** `ai_engine/` packages contain pure Python/ML code with zero Django imports.
- **Role-Based Access Control (RBAC):** Custom `User` model (`apps.accounts.User`) with email login and 6 roles (`ADMIN`, `GOVERNMENT`, `INSTITUTE`, `EMPLOYER`, `TRAINER`, `STUDENT`).
- **Environment-driven configuration:** Secrets and database credentials are loaded via `.env` / environment variables (`python-dotenv`).

---

## Prerequisites

- Python `3.11+`
- MySQL Server `8.0+`

---

## Setup & Installation

### 1. Create and activate virtual environment

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt
```

### 2. Configure environment variables

Copy `.env.example` to `.env` and update the values (especially `DJANGO_SECRET_KEY` and `DB_PASSWORD`):

```powershell
Copy-Item .env.example .env
```

### 3. Create MySQL database

```sql
CREATE DATABASE ps13_skill_platform
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;
```

### 4. Run migrations & create superuser

```powershell
python manage.py makemigrations
python manage.py migrate
python manage.py createsuperuser
```

### 5. Run development server

```powershell
python manage.py runserver
```

---

## Verification & Documentation

- **Health Check:** `GET http://127.0.0.1:8000/api/v1/health/`
- **Swagger UI:** `http://127.0.0.1:8000/api/docs/`
- **ReDoc:** `http://127.0.0.1:8000/api/redoc/`
- **OpenAPI Schema:** `http://127.0.0.1:8000/api/schema/`

Run tests:

```powershell
python manage.py test
```

See [docs/API.md](docs/API.md) for authentication request/response examples and RBAC details, and [docs/DATABASE_SCHEMA.md](docs/DATABASE_SCHEMA.md) for the database schema, relationships, and constraints.
