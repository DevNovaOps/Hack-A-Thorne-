"""Model tests for locations app."""

from django.db import IntegrityError
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from apps.locations.models import District, State


class LocationModelTests(TestCase):
    def setUp(self):
        self.state = State.objects.create(name="Maharashtra", code="MH")
        self.other_state = State.objects.create(name="Karnataka", code="KA")

    def test_create_district_within_state(self):
        district = District.objects.create(state=self.state, name="Pune", code="PUN")
        self.assertEqual(str(district), "Pune, Maharashtra")
        self.assertIn(district, self.state.districts.all())

    def test_duplicate_district_same_state_raises_integrity_error(self):
        District.objects.create(state=self.state, name="Pune")
        with self.assertRaises(IntegrityError):
            District.objects.create(state=self.state, name="Pune")

    def test_same_district_name_allowed_in_different_states(self):
        d1 = District.objects.create(state=self.state, name="Belgaum")
        d2 = District.objects.create(state=self.other_state, name="Belgaum")
        self.assertNotEqual(d1.pk, d2.pk)

    def test_state_delete_protected_when_districts_exist(self):
        District.objects.create(state=self.state, name="Nagpur")
        with self.assertRaises(ProtectedError):
            self.state.delete()
