"""Model tests for skills app."""

from django.db import IntegrityError
from django.test import TestCase

from apps.skills.models import Skill, SkillCategory, SkillType


class SkillModelTests(TestCase):
    def setUp(self):
        self.tech_cat = SkillCategory.objects.create(name="Software Engineering")
        self.soft_cat = SkillCategory.objects.create(name="Workplace Communication")

    def test_create_technical_and_soft_skills(self):
        python_skill = Skill.objects.create(
            name="Python",
            category=self.tech_cat,
            skill_type=SkillType.TECHNICAL,
        )
        comm_skill = Skill.objects.create(
            name="Technical Presentation",
            category=self.soft_cat,
            skill_type=SkillType.SOFT,
        )
        self.assertEqual(python_skill.skill_type, SkillType.TECHNICAL)
        self.assertEqual(comm_skill.skill_type, SkillType.SOFT)

    def test_duplicate_skill_name_rejected(self):
        Skill.objects.create(name="Welding", category=self.tech_cat)
        with self.assertRaises(IntegrityError):
            Skill.objects.create(name="Welding", category=self.soft_cat)
