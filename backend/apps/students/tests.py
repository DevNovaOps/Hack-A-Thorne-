"""Model tests for students app."""

from decimal import Decimal

from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.test import TestCase

from apps.accounts.models import UserRole
from apps.locations.models import District, State
from apps.skills.models import ProficiencyLevel, Skill, SkillCategory
from apps.students.models import StudentProfile, StudentSkill

User = get_user_model()


class StudentModelTests(TestCase):
    def setUp(self):
        self.state = State.objects.create(name="Kerala", code="KL")
        self.district = District.objects.create(state=self.state, name="Kochi")
        self.user = User.objects.create_user(
            email="learner@example.com",
            password="StrongPassword123!",
            full_name="Ananya Nair",
            role=UserRole.STUDENT,
        )
        self.student = StudentProfile.objects.create(
            user=self.user,
            qualification="B.Tech",
            specialization="Mechanical Engineering",
            district=self.district,
            graduation_year=2025,
        )
        cat = SkillCategory.objects.create(name="CAD & Design")
        self.skill = Skill.objects.create(name="AutoCAD", category=cat)

    def test_student_skill_mapping_and_uniqueness(self):
        record = StudentSkill.objects.create(
            student=self.student,
            skill=self.skill,
            proficiency_level=ProficiencyLevel.INTERMEDIATE,
            years_of_experience=Decimal("1.5"),
        )
        self.assertIn(self.skill, self.student.skills.all())
        self.assertEqual(record.proficiency_level, ProficiencyLevel.INTERMEDIATE)

        with self.assertRaises(IntegrityError):
            StudentSkill.objects.create(
                student=self.student,
                skill=self.skill,
                proficiency_level=ProficiencyLevel.ADVANCED,
            )

    def test_negative_experience_rejected(self):
        with self.assertRaises(IntegrityError):
            StudentSkill.objects.create(
                student=self.student,
                skill=self.skill,
                years_of_experience=Decimal("-0.5"),
            )
