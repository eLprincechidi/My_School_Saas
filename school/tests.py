from datetime import date, timedelta

from django.core.cache import cache
from rest_framework.test import APITestCase
from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from tenants.models import School
from .models import Attendance, ClassRoom, FeeInvoice, Student, Subject, Exam, Result



class ApiTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.a = School.objects.create(name="Alpha", slug="alpha")
        self.b = School.objects.create(name="Beta", slug="beta")
        self.admin = User.objects.create_user("admin_a", password="pw", school=self.a, role="admin")
        self.teacher = User.objects.create_user("teach_a", password="pw", school=self.a, role="teacher")
        self.acct = User.objects.create_user("acct_a", password="pw", school=self.a, role="accountant")
        self.admin_b = User.objects.create_user("admin_b", password="pw", school=self.b, role="admin")
        self.ca = ClassRoom.objects.create(school=self.a, name="JSS1", teacher=self.teacher)
        self.cb = ClassRoom.objects.create(school=self.b, name="JSS1")
        self.sa = Student.objects.create(school=self.a, admission_no="1", first_name="Ann", last_name="Alpha", classroom=self.ca)
        self.sb = Student.objects.create(school=self.b, admission_no="1", first_name="Bob", last_name="Beta", classroom=self.cb)

    # ---- auth ----
    def test_signup_login_me(self):
        r = self.client.post("/api/auth/signup/", {
            "school_name": "Gamma School", "first_name": "G", "last_name": "H", "email": "g@x.com",
            "username": "gadmin", "password": "Str0ng-pass-99"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertIn("access", r.data)
        self.assertEqual(School.objects.get(slug="gamma-school").users.get().role, "admin")
        r = self.client.post("/api/auth/login/", {"username": "gadmin", "password": "Str0ng-pass-99"}, format="json")
        self.assertEqual(r.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {r.data['access']}")
        me = self.client.get("/api/auth/me/")
        self.assertEqual(me.data["school"]["name"], "Gamma School")

    def test_signup_rejects_weak_password_and_duplicate_username(self):
        base = {"school_name": "X", "first_name": "a", "last_name": "b", "email": "a@b.com", "username": "u1"}
        self.assertEqual(self.client.post("/api/auth/signup/", {**base, "password": "123"}, format="json").status_code, 400)
        self.assertEqual(self.client.post("/api/auth/signup/", {**base, "username": "ADMIN_A", "password": "Str0ng-pass-99"}, format="json").status_code, 400)


    def test_requires_auth(self):
        self.assertEqual(self.client.get("/api/students/").status_code,401)


     # ---- isolation ----
    def test_list_and_detail_scoped(self):
        self.client.force_authenticate(self.admin)
        r = self.client.get("/api/students/")
        self.assertEqual([x["first_name"] for x in r.data["results"]], ["Ann"])
        self.assertEqual(self.client.get(f"/api/students/{self.sb.pk}/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/students/{self.sb.pk}/").status_code, 404)
        self.assertEqual(self.client.get(f"/api/students/{self.sb.pk}/report/").status_code, 404)

    def test_cannot_reference_other_school_objects(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/students/", {"admission_no": "9", "first_name": "X", "last_name": "Y",
                                                "classroom": self.cb.pk}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("classroom", r.data)


    def test_client_cannot_choose_school(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/subjects/", {"name": "Math", "school": self.b.pk}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(Subject.objects.get(name="Math").school, self.a)

    def test_unique_per_school_is_400_not_500(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/students/", {"admission_no": "1", "first_name": "X", "last_name": "Y"}, format="json")
        self.assertEqual(r.status_code, 400)
        # same admission number is fine in a different school
        self.client.force_authenticate(self.admin_b)
        Student.objects.filter(school=self.b).delete()
        r = self.client.post("/api/students/", {"admission_no": "1", "first_name": "X", "last_name": "Y"}, format="json")
        self.assertEqual(r.status_code, 201)

    # ---- roles ----
    def test_roles(self):
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.get("/api/students/").status_code, 200)
        self.assertEqual(self.client.post("/api/students/", {"admission_no": "2", "first_name": "a", "last_name": "b"}, format="json").status_code, 403)
        self.assertEqual(self.client.get("/api/invoices/").status_code, 403)
        self.assertEqual(self.client.get("/api/staff/").status_code, 403)
        self.client.force_authenticate(self.acct)
        self.assertEqual(self.client.get("/api/invoices/").status_code, 200)
        self.assertEqual(self.client.get("/api/classes/").status_code, 403)

    def test_plan_limit(self):
        Student.objects.bulk_create([Student(school=self.a, admission_no=f"x{i}", first_name="a", last_name="b") for i in range(49)])
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/students/", {"admission_no": "new", "first_name": "N", "last_name": "N"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("plan allows 50", str(r.data))


    # ---- features ----
    def test_attendance_mark(self):
        self.client.force_authenticate(self.teacher)
        r = self.client.post("/api/attendance/mark/", {"classroom": self.ca.pk, "date": "2026-01-05",
                             "records": [{"student": self.sa.pk, "status": "A"}]}, format="json")
        self.assertEqual(r.status_code, 200)
        r = self.client.post("/api/attendance/mark/", {"classroom": self.ca.pk, "date": "2026-01-05",
                             "records": [{"student": self.sa.pk, "status": "L"}]}, format="json")
        self.assertEqual(Attendance.objects.get(student=self.sa).status, "L")
        r = self.client.get(f"/api/attendance/?classroom={self.ca.pk}&date=2026-01-05")
        self.assertEqual(r.data["count"], 1)

        # a student from another school/class is rejected
        r = self.client.post("/api/attendance/mark/", {"classroom": self.ca.pk, "date": "2026-01-05",
                             "records": [{"student": self.sb.pk, "status": "P"}]}, format="json")
        self.assertEqual(r.status_code, 400)


    def test_results_bulk_and_report(self):
        sub = Subject.objects.create(school=self.a, name="Math")
        exam = Exam.objects.create(school=self.a, name="T1", classroom=self.ca)
        self.client.force_authenticate(self.teacher)
        r = self.client.post("/api/results/bulk/", {"exam": exam.pk, "subject": sub.pk,
                             "scores": [{"student": self.sa.pk, "score": "72.5"}]}, format="json")
        self.assertEqual(r.status_code, 200)
        self.client.post("/api/results/bulk/", {"exam": exam.pk, "subject": sub.pk,
                         "scores": [{"student": self.sa.pk, "score": "81"}]}, format="json")
        self.assertEqual(Result.objects.get().score, 81)
        bad = self.client.post("/api/results/bulk/", {"exam": exam.pk, "subject": sub.pk,
                               "scores": [{"student": self.sa.pk, "score": "101"}]}, format="json")
        self.assertEqual(bad.status_code, 400)
        rep = self.client.get(f"/api/students/{self.sa.pk}/report/").data
        self.assertEqual(rep["results"][0]["grade"], "A")
        self.assertEqual(rep["invoices"], [])  # teachers do not see fees


    def test_invoice_payment_flow(self):
        self.client.force_authenticate(self.acct)
        r = self.client.post("/api/invoices/", {"student": self.sa.pk, "title": "T1", "amount": "1000",
                             "due_date": str(date.today() + timedelta(days=5))}, format="json")
        self.assertEqual(r.status_code, 201)
        inv = r.data["id"]
        self.assertEqual(r.data["status"], "Unpaid")
        over = self.client.post("/api/payments/", {"invoice": inv, "amount": "1500", "method": "cash"}, format="json")
        self.assertEqual(over.status_code, 400)
        ok = self.client.post("/api/payments/", {"invoice": inv, "amount": "400", "method": "cash"}, format="json")
        self.assertEqual(ok.status_code, 201)
        got = self.client.get(f"/api/invoices/{inv}/").data
        self.assertEqual((got["paid"], got["balance"], got["status"]), ("400.00", "600.00", "Partial"))
        self.assertEqual(self.client.patch(f"/api/payments/{ok.data['id']}/", {"amount": "1"}, format="json").status_code, 405)
        dash = self.client.get("/api/dashboard/").data
        self.assertEqual(float(dash["outstanding_fees"]), 600.0)
        # cannot invoice another school's student
        r = self.client.post("/api/invoices/", {"student": self.sb.pk, "title": "x", "amount": "1", "due_date": "2030-01-01"}, format="json")
        self.assertEqual(r.status_code, 400)


    def test_staff_crud(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/staff/", {"username": "newt", "first_name": "N", "last_name": "T", "email": "n@t.com",
                             "role": "teacher", "password": "Abc12345!!x"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertNotIn("password", r.data)
        u = User.objects.get(username="newt")
        self.assertEqual(u.school, self.a)
        self.assertTrue(u.check_password("Abc12345!!x"))
        self.assertEqual(self.client.post("/api/staff/", {"username": "nop", "role": "teacher"}, format="json").status_code, 400)
        self.assertEqual(self.client.patch(f"/api/staff/{u.pk}/", {"first_name": "Z"}, format="json").status_code, 200)
        self.assertTrue(User.objects.get(pk=u.pk).check_password("Abc12345!!x"))
        self.assertEqual(self.client.delete(f"/api/staff/{self.admin.pk}/").status_code, 400)
        self.assertEqual(self.client.get(f"/api/staff/{self.admin_b.pk}/").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/staff/{u.pk}/").status_code, 204)


    def test_schema_and_dashboard(self):
        self.assertEqual(self.client.get("/api/schema/").status_code, 200)
        self.client.force_authenticate(self.teacher)
        d = self.client.get("/api/dashboard/").data
        self.assertEqual(d["students"], 1)
        self.assertNotIn("outstanding_fees", d)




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
