"""Model tests for labour_market app."""

from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase

from apps.accounts.models import UserRole
from apps.employers.models import EmployerProfile
from apps.industries.models import Industry, JobRole
from apps.labour_market.models import (
    EmploymentType,
    JobPosting,
    JobRequiredSkill,
    SourceType,
)
from apps.locations.models import District, State
from apps.skills.models import ProficiencyLevel, Skill, SkillCategory, SkillImportance

User = get_user_model()


class LabourMarketModelTests(TestCase):
    def setUp(self):
        state = State.objects.create(name="Rajasthan", code="RJ")
        self.district = District.objects.create(state=state, name="Jaipur")
        industry = Industry.objects.create(
            name="Renewable Energy",
            sector_classification="Green Energy",
        )
        self.job_role = JobRole.objects.create(
            title="Solar PV Technician",
            industry=industry,
        )
        emp_user = User.objects.create_user(
            email="solar@example.com",
            password="StrongPassword123!",
            full_name="Solar Hiring",
            role=UserRole.EMPLOYER,
        )
        self.employer = EmployerProfile.objects.create(
            user=emp_user,
            company_name="SunGrid Energy",
            industry=industry,
            district=self.district,
        )
        cat = SkillCategory.objects.create(name="Solar Installation")
        self.skill = Skill.objects.create(name="PV Array Wiring", category=cat)

    def test_job_posting_and_required_skill_uniqueness(self):
        job = JobPosting.objects.create(
            employer=self.employer,
            job_role=self.job_role,
            district=self.district,
            title="Junior Solar PV Technician",
            description="Install and maintain rooftop solar arrays.",
            employment_type=EmploymentType.FULL_TIME,
            experience_required=Decimal("1.0"),
            salary_min=Decimal("18000.00"),
            salary_max=Decimal("25000.00"),
            posted_date=date(2026, 12, 1),
            closing_date=date(2026, 12, 31),
            source_type=SourceType.EMPLOYER_DIRECT,
            source_name="PS13 Portal",
        )
        req = JobRequiredSkill.objects.create(
            job_posting=job,
            skill=self.skill,
            required_proficiency=ProficiencyLevel.INTERMEDIATE,
            importance=SkillImportance.CORE,
        )
        self.assertIn(self.skill, job.skills.all())
        self.assertIsNotNone(job.collected_at)
        self.assertEqual(req.skill, self.skill)

        with self.assertRaises(IntegrityError):
            JobRequiredSkill.objects.create(job_posting=job, skill=self.skill)

    def test_invalid_salary_range_rejected(self):
        with self.assertRaises(IntegrityError):
            JobPosting.objects.create(
                employer=self.employer,
                job_role=self.job_role,
                district=self.district,
                title="Invalid Salary Job",
                description="Salary max < salary min.",
                salary_min=Decimal("30000.00"),
                salary_max=Decimal("20000.00"),
                posted_date=date(2026, 12, 1),
            )
