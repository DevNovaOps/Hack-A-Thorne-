"""Model tests for employers app."""

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase

from apps.accounts.constants import VerificationStatus
from apps.accounts.models import UserRole
from apps.employers.models import CompanySize, EmployerProfile
from apps.industries.models import Industry
from apps.locations.models import District, State

User = get_user_model()


class EmployerProfileModelTests(TestCase):
    def setUp(self):
        self.state = State.objects.create(name="Tamil Nadu", code="TN")
        self.district = District.objects.create(state=self.state, name="Chennai")
        self.industry = Industry.objects.create(
            name="Information Technology",
            sector_classification="IT/ITeS",
        )
        self.user = User.objects.create_user(
            email="hr@techcorp.example.com",
            password="StrongPassword123!",
            full_name="HR Lead",
            role=UserRole.EMPLOYER,
        )

    def test_create_employer_profile_and_relationships(self):
        employer = EmployerProfile.objects.create(
            user=self.user,
            company_name="TechCorp India",
            industry=self.industry,
            district=self.district,
            company_size=CompanySize.MEDIUM,
        )
        self.assertEqual(employer.verification_status, VerificationStatus.PENDING)
        self.assertEqual(self.user.employer_profile, employer)
        self.assertIn(employer, self.industry.employers.all())
        self.assertIn(employer, self.district.employers.all())

    def test_one_employer_profile_per_user(self):
        EmployerProfile.objects.create(
            user=self.user,
            company_name="TechCorp India",
            industry=self.industry,
            district=self.district,
        )
        with self.assertRaises(IntegrityError):
            EmployerProfile.objects.create(
                user=self.user,
                company_name="Duplicate Corp",
                industry=self.industry,
                district=self.district,
            )
