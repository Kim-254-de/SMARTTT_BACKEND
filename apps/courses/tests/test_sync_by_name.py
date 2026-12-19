from datetime import date, time

from django.test import TestCase

from apps.accounts.models import User
from apps.courses.models import StudentUnit
from apps.courses.services import sync_units_for_student
from apps.departments.models import Department
from apps.rooms.models import Room
from apps.schedule.services import generate_for_user
from apps.timetable.models import AcademicTerm, TimetableSlot
from apps.units.models import Unit


class SyncByNameTests(TestCase):
    """A student's portal units matched to the timetable by code, and by name when one code is two units."""

    def setUp(self):
        self.term = AcademicTerm.objects.create(
            academic_year="2026/2027", semester=2, start_date=date(2027, 1, 11), end_date=date(2027, 4, 23), is_current=True
        )
        cs = Department.objects.create(name="Computer Science", code="CS")
        room = Room.objects.create(code="LH 1", name="LH 1", building="LH", capacity=100)
        self.desktop = Unit.objects.create(code="DIIT 0275", name="Desktop Applications Development", credit_hours=3, department=cs)
        self.accounts = Unit.objects.create(code="DIIT 0275", name="Computerized Accounting", credit_hours=3, department=cs)
        self.cosc = Unit.objects.create(code="COSC 103", name="Introduction to ICT Skills", credit_hours=3, department=cs)
        for unit, day in ((self.desktop, "mon"), (self.accounts, "wed"), (self.cosc, "fri")):
            TimetableSlot.objects.create(term=self.term, unit=unit, room=room, day_of_week=day, start_time=time(8), end_time=time(10))
        self.student = User.objects.create_user(username="s1", password="x", role="student", university_id="DIT/0001/25")

    def test_the_portal_name_picks_the_unit_when_one_code_is_two(self):
        result = sync_units_for_student(self.student, [
            {"unit_code": "DIIT0275", "unit_name": "COMPUTERIZED ACCOUNTING"},
            {"unit_code": "COSC 103", "unit_name": "INTRO TO ICT"},  # one unit with this code: matched whatever the name
        ])
        self.assertEqual(result["total_synced"], 2)
        self.assertEqual(
            set(StudentUnit.objects.filter(user=self.student).values_list("unit_id", flat=True)), {self.accounts.pk, self.cosc.pk}
        )
        schedule = generate_for_user(self.student)
        self.assertEqual(schedule["timetable"]["WED"][0]["unit_name"], "Computerized Accounting")
        self.assertEqual(schedule["timetable"]["MON"], [])
        self.assertEqual(schedule["summary"]["session_count"], 2)

    def test_without_a_name_the_unit_timetabled_this_term_is_taken(self):
        TimetableSlot.objects.filter(unit=self.desktop).delete()
        sync_units_for_student(self.student, [{"unit_code": "DIIT 0275"}])
        self.assertEqual(list(StudentUnit.objects.filter(user=self.student).values_list("unit_id", flat=True)), [self.accounts.pk])
