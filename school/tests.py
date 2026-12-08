from datetime import date

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from tenants.models import School
from .models import Attendance, ClassRoom, FeeInvoice, Student


class TenantTests(TestCase):
    def setUp(self):
        self.a = School.objects.create(name="Alpha", slug="alpha")
        self.b = School.objects.create(name="Beta", slug="beta")
        self.ua = User.objects.create_user("ua", password="pw12345!x", school=self.a, role="admin")
        self.teacher = User.objects.create_user("t", password="pw12345!x", school=self.a, role="teacher")
        self.ub = User.objects.create_user("ub", password="pw12345!x", school=self.b, role="admin")
        self.sa = Student.objects.create(school=self.a, admission_no="1", first_name="Ann", last_name="Alpha")
        self.sb = Student.objects.create(school=self.b, admission_no="1", first_name="Bob", last_name="Beta")

    def test_list_is_scoped(self):
        self.client.force_login(self.ua)
        r = self.client.get(reverse("students_list"))
        self.assertContains(r, "Ann")
        self.assertNotContains(r, "Bob")

    def test_cannot_touch_other_school_records(self):
        self.client.force_login(self.ua)
        for name in ("students_update", "students_delete", "student_detail"):
            self.assertEqual(self.client.get(reverse(name, args=[self.sb.pk])).status_code, 404)

    def test_same_admission_no_allowed_across_schools_but_not_within(self):
        self.client.force_login(self.ua)
        r = self.client.post(reverse("students_create"),
                             {"admission_no": "1", "first_name": "X", "last_name": "Y", "is_active": "on"})
        self.assertEqual(r.status_code, 200)  # form error, not a crash
        self.assertEqual(Student.objects.filter(school=self.a).count(), 1)

    def test_fk_choices_limited_to_school(self):
        cb = ClassRoom.objects.create(school=self.b, name="B1")
        self.client.force_login(self.ua)
        r = self.client.post(reverse("students_create"), {
            "admission_no": "9", "first_name": "X", "last_name": "Y", "classroom": cb.pk, "is_active": "on"})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Student.objects.filter(admission_no="9").exists())

    def test_role_enforced(self):
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(reverse("students_create")).status_code, 403)
        self.assertEqual(self.client.get(reverse("invoices_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("students_list")).status_code, 200)

    def test_plan_limit(self):
        Student.objects.bulk_create([Student(school=self.a, admission_no=f"x{i}", first_name="a", last_name="b")
                                     for i in range(49)])
        self.client.force_login(self.ua)
        r = self.client.post(reverse("students_create"), {"admission_no": "new", "first_name": "N", "last_name": "N"})
        self.assertContains(r, "plan allows 50")

    def test_subdomain_mismatch_logs_out(self):
        self.client.force_login(self.ua)
        r = self.client.get(reverse("dashboard"), HTTP_HOST="beta.localhost")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.client.get(reverse("dashboard"), HTTP_HOST="nope.localhost").status_code, 404)

    def test_signup_creates_school_and_admin(self):
        self.client.logout()
        r = self.client.post(reverse("signup"), {
            "school_name": "Gamma", "subdomain": "Gamma School", "first_name": "G", "last_name": "H",
            "email": "g@x.com", "username": "gadmin", "password": "Str0ng-pass-99"})
        self.assertEqual(r.status_code, 302)
        s = School.objects.get(slug="gamma-school")
        self.assertEqual(User.objects.get(username="gadmin").school, s)

    def test_attendance_and_payment_flow(self):
        c = ClassRoom.objects.create(school=self.a, name="JSS1")
        self.sa.classroom = c
        self.sa.save()
        self.client.force_login(self.ua)
        self.client.post(reverse("attendance"), {"classroom": c.pk, "date": "2026-01-05", f"status_{self.sa.pk}": "A"})
        self.assertEqual(Attendance.objects.get(student=self.sa).status, "A")
        inv = FeeInvoice.objects.create(school=self.a, student=self.sa, title="T1", amount=1000, due_date=date(2030, 1, 1))
        r = self.client.post(reverse("payment_create", args=[inv.pk]), {"amount": "1500", "method": "cash", "paid_on": "2026-01-05"})
        self.assertEqual(r.status_code, 200)  # overpayment rejected
        self.client.post(reverse("payment_create", args=[inv.pk]), {"amount": "400", "method": "cash", "paid_on": "2026-01-05"})
        inv = FeeInvoice.objects.get(pk=inv.pk)
        self.assertEqual(inv.balance, 600)
        self.assertEqual(inv.status_label, "Partial")
        self.assertEqual(self.client.get(reverse("payment_create", args=[FeeInvoice.objects.create(
            school=self.b, student=self.sb, title="x", amount=1, due_date=date(2030, 1, 1)).pk])).status_code, 404)

    def test_staff_create_hashes_password(self):
        self.client.force_login(self.ua)
        self.client.post(reverse("staff_create"), {"username": "newt", "first_name": "N", "last_name": "T",
                                                    "email": "", "role": "teacher", "password": "Abc12345!!"})
        u = User.objects.get(username="newt")
        self.assertEqual(u.school, self.a)
        self.assertTrue(u.check_password("Abc12345!!"))
