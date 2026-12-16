"""Model tests for courses app."""

from django.db import IntegrityError
from django.test import TestCase

from apps.courses.models import Course, CourseLevel, CourseSkill, CourseStatus
from apps.industries.models import Industry
from apps.institutions.models import Institution
from apps.locations.models import District, State
from apps.skills.models import ProficiencyLevel, Skill, SkillCategory, SkillImportance


class CourseModelTests(TestCase):
    def setUp(self):
        state = State.objects.create(name="Telangana", code="TS")
        district = District.objects.create(state=state, name="Hyderabad")
        self.industry = Industry.objects.create(
            name="Electronics",
            sector_classification="Manufacturing",
        )
        self.institution = Institution.objects.create(
            name="Hyderabad Electronics Academy",
            district=district,
        )
        cat = SkillCategory.objects.create(name="Embedded Systems")
        self.skill = Skill.objects.create(name="PCB Soldering", category=cat)

    def test_course_and_course_skill_relationships(self):
        course = Course.objects.create(
            title="Industrial PCB Assembly",
            course_code="ELEC-101",
            industry=self.industry,
            institution=self.institution,
            duration=120,
            course_level=CourseLevel.INTERMEDIATE,
            status=CourseStatus.ACTIVE,
        )
        cs = CourseSkill.objects.create(
            course=course,
            skill=self.skill,
            required_proficiency=ProficiencyLevel.INTERMEDIATE,
            importance=SkillImportance.CORE,
        )
        self.assertIn(self.skill, course.skills.all())
        self.assertEqual(cs.course, course)

        with self.assertRaises(IntegrityError):
            CourseSkill.objects.create(course=course, skill=self.skill)

    def test_zero_duration_rejected(self):
        with self.assertRaises(IntegrityError):
            Course.objects.create(
                title="Invalid Course",
                course_code="BAD-001",
                duration=0,
            )
