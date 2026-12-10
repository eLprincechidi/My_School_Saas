from datetime import date, timedelta

from django.core.cache import cache
from rest_framework.test import APITestCase

from accounts.models import User
from tenants.models import School
from .models import (Announcement, Attendance, ClassRoom, Exam, FeeInvoice, Guardianship, Payment, Result,
                     Student, Subject)

PW = "Str0ng-pass-99"


class PortalTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.a = School.objects.create(name="Alpha", slug="alpha")
        self.b = School.objects.create(name="Beta", slug="beta")
        self.admin = User.objects.create_user("admin_a", password=PW, school=self.a, role="admin")
        self.teacher = User.objects.create_user("teach_a", password=PW, school=self.a, role="teacher")
        self.admin_b = User.objects.create_user("admin_b", password=PW, school=self.b, role="admin")
        self.c1 = ClassRoom.objects.create(school=self.a, name="JSS1", teacher=self.teacher)
        self.cb = ClassRoom.objects.create(school=self.b, name="JSS1")
        mk = lambda n, c, sch=self.a: Student.objects.create(school=sch, admission_no=n, first_name=n, last_name="Kid", classroom=c)
        self.s1, self.s2, self.s3 = mk("A1", self.c1), mk("A2", self.c1), mk("A3", self.c1)
        self.sb = mk("B1", self.cb, self.b)
        self.math = Subject.objects.create(school=self.a, name="Math")
        self.eng = Subject.objects.create(school=self.a, name="English")
        self.exam = Exam.objects.create(school=self.a, name="T1", classroom=self.c1)
        Result.objects.create(school=self.a, exam=self.exam, student=self.s1, subject=self.math, score=80)
        Result.objects.create(school=self.a, exam=self.exam, student=self.s1, subject=self.eng, score=60)
        Result.objects.create(school=self.a, exam=self.exam, student=self.s2, subject=self.math, score=30)
        for d, st in ((1, "P"), (2, "A"), (3, "L"), (4, "P")):
            Attendance.objects.create(school=self.a, student=self.s1, date=date(2026, 1, d), status=st)
        inv = FeeInvoice.objects.create(school=self.a, student=self.s1, title="T1 fees", amount=1000,
                                        due_date=date.today() + timedelta(days=9))
        Payment.objects.create(school=self.a, invoice=inv, amount=250, method="cash")
        FeeInvoice.objects.create(school=self.a, student=self.s2, title="S2 secret", amount=5, due_date=date(2030, 1, 1))

    # ---- admin creates logins
    def test_admin_creates_student_login_and_student_signs_in(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post(f"/api/students/{self.s1.pk}/account/", {"username": "a1.alpha", "password": PW}, format="json")
        self.assertEqual(r.status_code, 201)
        u = User.objects.get(username="a1.alpha")
        self.assertEqual((u.role, u.school), ("student", self.a))
        self.assertEqual(Student.objects.get(pk=self.s1.pk).user, u)
        self.assertEqual(self.client.get(f"/api/students/{self.s1.pk}/").data["username"], "a1.alpha")
        # reset password / duplicate username / weak password
        self.assertEqual(self.client.post(f"/api/students/{self.s1.pk}/account/", {"username": "a1.alpha", "password": "Another-pass-77"}, format="json").status_code, 200)
        self.assertEqual(self.client.post(f"/api/students/{self.s2.pk}/account/", {"username": "A1.ALPHA", "password": PW}, format="json").status_code, 400)
        self.assertEqual(self.client.post(f"/api/students/{self.s2.pk}/account/", {"username": "x", "password": "123"}, format="json").status_code, 400)
        self.client.force_authenticate(None)
        login = self.client.post("/api/auth/login/", {"username": "a1.alpha", "password": "Another-pass-77"}, format="json")
        self.assertEqual(login.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {login.data['access']}")
        self.assertEqual(self.client.get("/api/auth/me/").data["role"], "student")

    def test_only_admin_can_manage_logins_and_other_school_404(self):
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.post(f"/api/students/{self.s1.pk}/account/", {"username": "z", "password": PW}, format="json").status_code, 403)
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f"/api/students/{self.sb.pk}/account/", {"username": "z", "password": PW}, format="json").status_code, 404)

    def test_remove_student_login(self):
        u = User.objects.create_user("gone", password=PW, school=self.a, role="student")
        self.s1.user = u
        self.s1.save()
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f"/api/students/{self.s1.pk}/account/").status_code, 204)
        self.assertFalse(User.objects.filter(username="gone").exists())
        self.assertFalse(Student.objects.get(pk=self.s1.pk).user_id)

    def test_admin_creates_parent_with_children(self):
        self.client.force_authenticate(self.admin)
        r = self.client.post("/api/parents/", {"username": "mum", "first_name": "M", "last_name": "Kid", "phone": "080",
                             "password": PW, "child_ids": [self.s1.pk, self.s2.pk]}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(sorted(c["id"] for c in r.data["children"]), sorted([self.s1.pk, self.s2.pk]))
        self.assertNotIn("password", r.data)
        pid = r.data["id"]
        # replace children set
        r = self.client.patch(f"/api/parents/{pid}/", {"child_ids": [self.s3.pk]}, format="json")
        self.assertEqual([c["id"] for c in r.data["children"]], [self.s3.pk])
        # can't link another school's child; password required; role forced to parent
        bad = self.client.post("/api/parents/", {"username": "bad", "password": PW, "child_ids": [self.sb.pk]}, format="json")
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.client.post("/api/parents/", {"username": "nopw"}, format="json").status_code, 400)
        self.assertEqual(User.objects.get(pk=pid).role, "parent")
        # staff endpoint neither lists nor creates portal roles
        self.assertEqual(self.client.post("/api/staff/", {"username": "sneak", "role": "parent", "password": PW}, format="json").status_code, 400)
        self.assertNotIn("mum", [u["username"] for u in self.client.get("/api/staff/?page_size=100").data["results"]])
        self.assertEqual(self.client.get(f"/api/staff/{pid}/").status_code, 404)
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.get("/api/parents/").status_code, 403)

    # ---- what portal users can see
    def _parent(self, *kids):
        p = User.objects.create_user("parent1", password=PW, school=self.a, role="parent", first_name="Pat")
        for k in kids:
            Guardianship.objects.create(school=self.a, parent=p, student=k)
        return p

    def test_parent_sees_only_linked_children(self):
        p = self._parent(self.s1)
        self.client.force_authenticate(p)
        kids = self.client.get("/api/portal/children/").data
        self.assertEqual([k["id"] for k in kids], [self.s1.pk])
        self.assertEqual(self.client.get(f"/api/portal/children/{self.s2.pk}/").status_code, 404)  # sibling-in-class, not linked
        self.assertEqual(self.client.get(f"/api/portal/children/{self.sb.pk}/").status_code, 404)  # other school

    def test_overview_contents(self):
        self.client.force_authenticate(self._parent(self.s1, self.s2))
        d = self.client.get(f"/api/portal/children/{self.s1.pk}/").data
        self.assertEqual(d["student"]["class_teacher"], str(self.teacher))
        ex = d["results"][0]
        self.assertEqual((ex["exam"], len(ex["entries"]), str(ex["average"]), ex["grade"]), ("T1", 2, "70.00", "A"))
        self.assertEqual(d["attendance"]["counts"], {"P": 2, "A": 1, "L": 1, "E": 0})
        self.assertEqual(d["attendance"]["rate"], 75)
        self.assertEqual((str(d["fees"]["billed"]), str(d["fees"]["paid"]), str(d["fees"]["balance"])), ("1000.00", "250.00", "750.00"))
        self.assertEqual(d["fees"]["invoices"][0]["payments"][0]["method"], "Cash")
        self.assertEqual(d["fees"]["invoices"][0]["status"], "Partial")
        # second child has a different invoice; nothing leaks between children
        d2 = self.client.get(f"/api/portal/children/{self.s2.pk}/").data
        self.assertEqual([i["title"] for i in d2["fees"]["invoices"]], ["S2 secret"])

    def test_student_sees_only_self(self):
        u = User.objects.create_user("stud", password=PW, school=self.a, role="student")
        self.s1.user = u
        self.s1.save()
        self.client.force_authenticate(u)
        self.assertEqual([k["id"] for k in self.client.get("/api/portal/children/").data], [self.s1.pk])
        self.assertEqual(self.client.get(f"/api/portal/children/{self.s1.pk}/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/portal/children/{self.s2.pk}/").status_code, 404)

    def test_portal_users_blocked_from_every_staff_endpoint(self):
        parent = self._parent(self.s1)
        student = User.objects.create_user("stud", password=PW, school=self.a, role="student")
        for user in (parent, student):
            self.client.force_authenticate(user)
            for path in ("students", "classes", "subjects", "exams", "results", "attendance", "invoices",
                         "payments", "staff", "parents", "announcements", "dashboard"):
                self.assertEqual(self.client.get(f"/api/{path}/").status_code, 403, f"{user.role} -> {path}")
            self.assertEqual(self.client.get(f"/api/students/{self.s1.pk}/report/").status_code, 403)
            self.assertEqual(self.client.post("/api/results/bulk/", {}, format="json").status_code, 403)
            self.assertEqual(self.client.post("/api/portal/children/", {}, format="json").status_code, 403)  # read-only
            self.assertEqual(self.client.delete(f"/api/portal/children/{self.s1.pk}/").status_code, 403)

    def test_staff_cannot_use_portal_endpoints(self):
        for u in (self.admin, self.teacher):
            self.client.force_authenticate(u)
            self.assertEqual(self.client.get("/api/portal/children/").status_code, 403)

    def test_announcements_audience(self):
        mk = lambda t, aud: Announcement.objects.create(school=self.a, title=t, body="b", audience=aud, author=self.admin)
        mk("everyone", "all"); mk("kids", "students"); mk("mums", "parents")
        Announcement.objects.create(school=self.b, title="other school", body="x", audience="all")
        self.client.force_authenticate(self._parent(self.s1))
        self.assertEqual(sorted(a["title"] for a in self.client.get("/api/portal/announcements/").data), ["everyone", "mums"])
        stud = User.objects.create_user("stud", password=PW, school=self.a, role="student")
        self.client.force_authenticate(stud)
        self.assertEqual(sorted(a["title"] for a in self.client.get("/api/portal/announcements/").data), ["everyone", "kids"])

    def test_staff_post_announcements(self):
        self.client.force_authenticate(self.teacher)
        r = self.client.post("/api/announcements/", {"title": "PTA", "body": "Friday", "audience": "parents"}, format="json")
        self.assertEqual((r.status_code, r.data["author_name"]), (201, str(self.teacher)))
        self.client.force_authenticate(self.admin_b)
        self.assertEqual(self.client.get("/api/announcements/").data["count"], 0)
