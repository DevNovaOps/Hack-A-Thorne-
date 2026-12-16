"""Model tests for industries app."""

from django.db import IntegrityError
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from apps.industries.models import ExperienceLevel, Industry, JobRole


class IndustryModelTests(TestCase):
    def setUp(self):
        self.industry = Industry.objects.create(
            name="Automotive Manufacturing",
            sector_classification="Manufacturing",
            description="Vehicle and component manufacturing.",
        )

    def test_create_job_role_for_industry(self):
        role = JobRole.objects.create(
            title="CNC Machine Operator",
            industry=self.industry,
            experience_level=ExperienceLevel.ENTRY,
        )
        self.assertEqual(role.industry, self.industry)
        self.assertEqual(str(role), "CNC Machine Operator (Automotive Manufacturing)")

    def test_duplicate_role_title_in_same_industry_rejected(self):
        JobRole.objects.create(title="CNC Machine Operator", industry=self.industry)
        with self.assertRaises(IntegrityError):
            JobRole.objects.create(title="CNC Machine Operator", industry=self.industry)

    def test_industry_delete_protected_when_job_role_exists(self):
        JobRole.objects.create(title="Quality Inspector", industry=self.industry)
        with self.assertRaises(ProtectedError):
            self.industry.delete()
