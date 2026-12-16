# PS13 Database Schema Reference

This document describes the normalized MySQL (`utf8mb4`, `STRICT_TRANS_TABLES`) relational schema implemented across the core Django apps in `backend/apps/`.

---

## Entity-Relationship Overview

```mermaid
erDiagram
    User ||--o| StudentProfile : "optional 1:1 (STUDENT)"
    User ||--o| EmployerProfile : "optional 1:1 (EMPLOYER)"
    User ||--o| Institution : "optional 1:1 (INSTITUTE)"

    State ||--o{ District : "contains (PROTECT)"

    Industry ||--o{ JobRole : "defines (PROTECT)"
    Industry ||--o{ EmployerProfile : "classifies (PROTECT)"
    Industry ||--o{ Course : "aligns (SET_NULL)"

    District ||--o{ EmployerProfile : "locates (PROTECT)"
    District ||--o{ Institution : "locates (PROTECT)"
    District ||--o{ StudentProfile : "locates (PROTECT)"
    District ||--o{ JobPosting : "demands in (PROTECT)"

    SkillCategory ||--o{ Skill : "groups (PROTECT)"

    StudentProfile ||--o{ StudentSkill : "possesses (CASCADE)"
    Skill ||--o{ StudentSkill : "referenced by (PROTECT)"

    Institution ||--o{ Course : "offers (PROTECT)"
    Course ||--o{ CourseSkill : "teaches (CASCADE)"
    Skill ||--o{ CourseSkill : "targeted by (PROTECT)"

    EmployerProfile ||--o{ JobPosting : "posts (PROTECT)"
    JobRole ||--o{ JobPosting : "categorizes (PROTECT)"
    JobPosting ||--o{ JobRequiredSkill : "requires (CASCADE)"
    Skill ||--o{ JobRequiredSkill : "demanded by (PROTECT)"
```

---

## Implemented Models

### 1. Accounts (`apps/accounts/models.py`)

#### `User` (`accounts_users`)
Custom email-authenticated user model with RBAC roles (`ADMIN`, `GOVERNMENT`, `INSTITUTE`, `EMPLOYER`, `TRAINER`, `STUDENT`).

| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `email` | `EmailField(255)` | Unique, indexed, `USERNAME_FIELD` |
| `full_name` | `CharField(150)` | Required |
| `phone_number` | `CharField(20)` | Optional |
| `role` | `CharField(20)` | Choices: `ADMIN`, `GOVERNMENT`, `INSTITUTE`, `EMPLOYER`, `TRAINER`, `STUDENT`; indexed |
| `is_active` | `BooleanField` | Default `True` |
| `is_staff` | `BooleanField` | Default `False` |
| `is_verified` | `BooleanField` | Default `False` |
| `created_at` | `DateTimeField` | Auto-set on create |
| `updated_at` | `DateTimeField` | Auto-updated |

---

### 2. Locations (`apps/locations/models.py`)

#### `State` (`locations_states`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `name` | `CharField(120)` | Unique; indexed (`idx_state_name`) |
| `code` | `CharField(16)` | Unique, nullable (`null=True, blank=True`) |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

#### `District` (`locations_districts`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `state` | `ForeignKey(State)` | `on_delete=PROTECT`, `related_name="districts"` |
| `name` | `CharField(120)` | Indexed (`idx_district_name`, `idx_district_state_name`) |
| `code` | `CharField(20)` | Optional district code |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

**Constraints:** `UniqueConstraint(fields=["state", "name"], name="uq_district_state_name")`.

---

### 3. Industries (`apps/industries/models.py`)

#### `Industry` (`industries_industries`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `name` | `CharField(150)` | Unique |
| `description` | `TextField` | Optional |
| `sector_classification` | `CharField(100)` | Indexed (`idx_industry_sector_active`) |
| `is_active` | `BooleanField` | Default `True`, indexed |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

#### `JobRole` (`industries_job_roles`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `title` | `CharField(150)` | Indexed (`idx_job_role_title`) |
| `industry` | `ForeignKey(Industry)` | `on_delete=PROTECT`, `related_name="job_roles"` |
| `description` | `TextField` | Optional |
| `experience_level` | `CharField(20)` | Choices: `ENTRY`, `MID`, `SENIOR`, `LEAD`; indexed |
| `is_active` | `BooleanField` | Default `True`, indexed |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

**Constraints & Indexes:**
- `UniqueConstraint(fields=["industry", "title"], name="uq_job_role_industry_title")`
- Indexes: `idx_job_role_ind_active`, `idx_job_role_title`

---

### 4. Skills (`apps/skills/models.py`)

Shared taxonomy enums:
- `SkillType`: `TECHNICAL`, `SOFT`, `DOMAIN`, `DIGITAL`
- `ProficiencyLevel`: `BEGINNER`, `INTERMEDIATE`, `ADVANCED`, `EXPERT`
- `SkillImportance`: `CORE`, `PREFERRED`, `OPTIONAL`

#### `SkillCategory` (`skills_categories`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `name` | `CharField(120)` | Unique |
| `description` | `TextField` | Optional |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

#### `Skill` (`skills_skills`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `name` | `CharField(150)` | Unique canonical skill name |
| `category` | `ForeignKey(SkillCategory)` | `on_delete=PROTECT`, `related_name="skills"` |
| `description` | `TextField` | Optional |
| `skill_type` | `CharField(20)` | Choices: `TECHNICAL`, `SOFT`, `DOMAIN`, `DIGITAL`; indexed |
| `is_active` | `BooleanField` | Default `True`, indexed |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

**Indexes:** `idx_skill_cat_type`, `idx_skill_active_type`.

---

### 5. Employers (`apps/employers/models.py`)

#### `EmployerProfile` (`employers_profiles`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `user` | `OneToOneField(User)` | `on_delete=CASCADE`, `related_name="employer_profile"` |
| `company_name` | `CharField(190)` | Indexed |
| `industry` | `ForeignKey(Industry)` | `on_delete=PROTECT`, `related_name="employers"` |
| `district` | `ForeignKey(District)` | `on_delete=PROTECT`, `related_name="employers"` |
| `company_size` | `CharField(20)` | Choices: `MICRO`, `SMALL`, `MEDIUM`, `LARGE`, `ENTERPRISE`; indexed |
| `website` | `URLField(255)` | Optional |
| `description` | `TextField` | Optional |
| `verification_status` | `CharField(20)` | Choices: `PENDING`, `VERIFIED`, `REJECTED`; indexed |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

**Indexes:** `idx_emp_ind_dist`, `idx_emp_verif`.

---

### 6. Institutions (`apps/institutions/models.py`)

#### `Institution` (`institutions_institutions`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `user` | `OneToOneField(User)` | `on_delete=CASCADE`, `null=True, blank=True`, `related_name="institution_profile"` |
| `name` | `CharField(190)` | Indexed |
| `institution_type` | `CharField(30)` | Choices: `ITI`, `POLYTECHNIC`, `UNIVERSITY`, `SKILL_CENTER`, `CORPORATE_ACADEMY`, `OTHER`; indexed |
| `district` | `ForeignKey(District)` | `on_delete=PROTECT`, `related_name="institutions"` |
| `address` | `TextField` | Optional |
| `affiliation` | `CharField(190)` | Optional (e.g., NCVT, AICTE, State Board) |
| `verification_status` | `CharField(20)` | Choices: `PENDING`, `VERIFIED`, `REJECTED`; indexed |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

**Constraints & Indexes:**
- `UniqueConstraint(fields=["name", "district"], name="uq_institution_name_district")`
- Indexes: `idx_inst_dist_type`, `idx_inst_verif`

---

### 7. Students (`apps/students/models.py`)

#### `StudentProfile` (`students_profiles`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `user` | `OneToOneField(User)` | `on_delete=CASCADE`, `related_name="student_profile"` |
| `qualification` | `CharField(150)` | Highest / current qualification |
| `specialization` | `CharField(150)` | Optional |
| `district` | `ForeignKey(District)` | `on_delete=PROTECT`, `related_name="students"` |
| `graduation_year` | `PositiveSmallIntegerField` | Optional |
| `career_interest` | `TextField` | Optional |
| `skills` | `ManyToManyField(Skill)` | `through="StudentSkill"`, `related_name="students"` |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

#### `StudentSkill` (`students_skills`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `student` | `ForeignKey(StudentProfile)` | `on_delete=CASCADE`, `related_name="student_skills"` |
| `skill` | `ForeignKey(Skill)` | `on_delete=PROTECT`, `related_name="student_skills"` |
| `proficiency_level` | `CharField(20)` | `ProficiencyLevel.choices`; indexed |
| `years_of_experience` | `DecimalField(4, 1)` | Default `0`, `>= 0` |
| `verified_status` | `CharField(20)` | `VerificationStatus.choices`; indexed |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

**Constraints & Indexes:**
- `UniqueConstraint(fields=["student", "skill"], name="uq_student_skill")`
- `CheckConstraint(years_of_experience >= 0, name="chk_student_skill_exp_nonneg")`
- Indexes: `idx_stu_dist_grad`, `idx_stu_skill_prof`

---

### 8. Courses (`apps/courses/models.py`)

#### `Course` (`courses_courses`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `title` | `CharField(190)` | Indexed |
| `description` | `TextField` | Optional |
| `course_code` | `CharField(50)` | Unique |
| `industry` | `ForeignKey(Industry)` | `on_delete=SET_NULL`, `null=True, blank=True`, `related_name="courses"` |
| `institution` | `ForeignKey(Institution)` | `on_delete=PROTECT`, `null=True, blank=True`, `related_name="courses"` |
| `duration` | `PositiveIntegerField` | Duration in hours (`> 0`) |
| `qualification_required` | `CharField(150)` | Optional |
| `course_level` | `CharField(20)` | Choices: `FOUNDATION`, `INTERMEDIATE`, `ADVANCED`, `DIPLOMA`, `CERTIFICATION`; indexed |
| `status` | `CharField(20)` | Choices: `DRAFT`, `ACTIVE`, `NEEDS_REVISION`, `OBSOLETE`, `ARCHIVED`; indexed |
| `skills` | `ManyToManyField(Skill)` | `through="CourseSkill"`, `related_name="courses"` |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

#### `CourseSkill` (`courses_skills`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `course` | `ForeignKey(Course)` | `on_delete=CASCADE`, `related_name="course_skills"` |
| `skill` | `ForeignKey(Skill)` | `on_delete=PROTECT`, `related_name="course_skills"` |
| `required_proficiency` | `CharField(20)` | `ProficiencyLevel.choices`; indexed |
| `importance` | `CharField(20)` | `SkillImportance.choices`; indexed |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

**Constraints & Indexes:**
- `CheckConstraint(duration > 0, name="chk_course_duration_gt_zero")`
- `UniqueConstraint(fields=["course", "skill"], name="uq_course_skill")`
- Indexes: `idx_course_ind_status`, `idx_course_inst_status`, `idx_course_level`, `idx_crs_skill_prof`

---

### 9. Labour Market (`apps/labour_market/models.py`)

#### `JobPosting` (`labour_market_job_postings`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `employer` | `ForeignKey(EmployerProfile)` | `on_delete=PROTECT`, `null=True, blank=True`, `related_name="job_postings"` |
| `job_role` | `ForeignKey(JobRole)` | `on_delete=PROTECT`, `related_name="job_postings"` |
| `district` | `ForeignKey(District)` | `on_delete=PROTECT`, `related_name="job_postings"` |
| `title` | `CharField(190)` | Indexed |
| `description` | `TextField` | Required |
| `employment_type` | `CharField(20)` | Choices: `FULL_TIME`, `PART_TIME`, `CONTRACT`, `APPRENTICESHIP`, `INTERNSHIP`; indexed |
| `experience_required` | `DecimalField(4, 1)` | Default `0`, `>= 0` |
| `salary_min` | `DecimalField(12, 2)` | Nullable, `>= 0` |
| `salary_max` | `DecimalField(12, 2)` | Nullable, `>= 0` and `>= salary_min` |
| `posted_date` | `DateField` | Indexed |
| `closing_date` | `DateField` | Nullable, `>= posted_date` |
| `source_type` | `CharField(30)` | Choices: `EMPLOYER_DIRECT`, `JOB_PORTAL`, `GOVERNMENT_PORTAL`, `EMPLOYER_SURVEY`, `INDUSTRY_CONSULTATION`, `OTHER`; indexed |
| `source_name` | `CharField(150)` | Optional source label |
| `source_url` | `URLField(500)` | Optional source URL |
| `collected_at` | `DateTimeField` | Auto-set provenance collection timestamp; indexed |
| `is_active` | `BooleanField` | Default `True`; indexed |
| `skills` | `ManyToManyField(Skill)` | `through="JobRequiredSkill"`, `related_name="job_postings"` |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

#### `JobRequiredSkill` (`labour_market_job_required_skills`)
| Field | Type | Constraints / Notes |
|---|---|---|
| `id` | `BigAutoField` | Primary key |
| `job_posting` | `ForeignKey(JobPosting)` | `on_delete=CASCADE`, `related_name="required_skills"` |
| `skill` | `ForeignKey(Skill)` | `on_delete=PROTECT`, `related_name="job_requirements"` |
| `required_proficiency` | `CharField(20)` | `ProficiencyLevel.choices`; indexed |
| `importance` | `CharField(20)` | `SkillImportance.choices`; indexed |
| `created_at`, `updated_at` | `DateTimeField` | Audit timestamps |

**Constraints & Indexes:**
- `UniqueConstraint(fields=["job_posting", "skill"], name="uq_job_posting_skill")`
- `CheckConstraint` guards on `experience_required`, `salary_min`, `salary_max`, salary range (`salary_max >= salary_min`), and date range (`closing_date >= posted_date`)
- Indexes: `idx_job_dist_active_date`, `idx_job_role_dist_active`, `idx_job_emp_active`, `idx_job_src_collected`, `idx_job_req_skill_prof`

---

## Key Design Decisions

1. **No redundant derived fields:** `JobPosting` references `JobRole`, which already links to `Industry`. Industry-level demand queries traverse `job_role__industry` cleanly without duplicating an `industry` column on `JobPosting`.
2. **Referential safety (`PROTECT` vs `CASCADE`):** Reference taxonomies (`State`, `District`, `Industry`, `JobRole`, `SkillCategory`, `Skill`, `Institution`) use `on_delete=PROTECT` so deleting master records does not silently destroy historical labour-market or learner data. Profile ownership (`User -> Profile`) and join tables (`StudentSkill`, `CourseSkill`, `JobRequiredSkill`) cascade cleanly from their parent entity.
3. **Flexible provenance & catalog seeding:**
   - `Institution.user` is nullable (`OneToOneField(..., null=True, blank=True)`) so public/government institution catalogs can be loaded before an `INSTITUTE` account claims them.
   - `JobPosting.employer` is nullable (`ForeignKey(..., null=True, blank=True)`) so external job-portal, survey, and consultation signals can be stored alongside direct employer postings while preserving source provenance (`source_type`, `source_name`, `source_url`, `collected_at`).
4. **MySQL compatibility:** Monetary values use `DecimalField(max_digits=12, decimal_places=2)`; indexed string fields stay within `max_length <= 190` for safe `utf8mb4` InnoDB indexing; `CheckConstraint` rules require MySQL `8.0.16+`.
