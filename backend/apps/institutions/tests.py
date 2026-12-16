"""Model tests for institutions app."""

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase

from apps.accounts.models import UserRole
from apps.institutions.models import Institution, InstitutionType
from apps.locations.models import District, State

User = get_user_model()


class InstitutionModelTests(TestCase):
    def setUp(self):
        self.state = State.objects.create(name="Gujarat", code="GJ")
        self.district = District.objects.create(state=self.state, name="Ahmedabad")
        self.user = User.objects.create_user(
            email="admin@iti.example.com",
            password="StrongPassword123!",
            full_name="ITI Principal",
            role=UserRole.INSTITUTE,
        )

    def test_create_institution_with_and_without_user(self):
        inst1 = Institution.objects.create(
            user=self.user,
            name="Government ITI Ahmedabad",
            institution_type=InstitutionType.ITI,
            district=self.district,
            affiliation="NCVT",
        )
        inst2 = Institution.objects.create(
            name="Regional Skill Center",
            institution_type=InstitutionType.SKILL_CENTER,
            district=self.district,
        )
        self.assertEqual(self.user.institution_profile, inst1)
        self.assertIsNone(inst2.user)

    def test_duplicate_institution_name_in_same_district_rejected(self):
        Institution.objects.create(name="City Polytechnic", district=self.district)
        with self.assertRaises(IntegrityError):
            Institution.objects.create(name="City Polytechnic", district=self.district)
