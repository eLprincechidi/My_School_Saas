from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.functional import cached_property
from django.views import View
from django.views.generic import CreateView, DetailView

from accounts.models import User
from tenants.mixins import RoleRequiredMixin
from .crud import make_crud
from .forms import (ClassRoomForm, ExamForm, InvoiceForm, PaymentForm, StaffForm, StudentForm,
                    SubjectForm)
from .models import (Attendance, ClassRoom, Exam, FeeInvoice, Payment, Result, Student, Subject)

STAFF = ("admin", "teacher")


def _int(v):
    return int(v) if v and str(v).isdigit() else None


def _student_limit(school):
    limit = school.student_limit
    if limit is not None and Student.objects.filter(school=school, is_active=True).count() >= limit:
        return f"Your {school.get_plan_display()} plan allows {limit} active students. Upgrade to add more."


CRUD = {
    "students": make_crud(Student, StudentForm, "students", "Students",
                          [("Adm. no", "admission_no"), ("Name", "full_name"), ("Class", "classroom"),
                           ("Guardian", "guardian_name"), ("Phone", "guardian_phone"), ("Active", "is_active")],
                          select=("classroom",), search=("first_name", "last_name", "admission_no"),
                          detail="student_detail", can_create=_student_limit),
    "classes": make_crud(ClassRoom, ClassRoomForm, "classes", "Classes",
                         [("Class", "name"), ("Class teacher", "teacher")], select=("teacher",)),
    "subjects": make_crud(Subject, SubjectForm, "subjects", "Subjects", [("Subject", "name"), ("Code", "code")]),
    "exams": make_crud(Exam, ExamForm, "exams", "Exams",
                       [("Exam", "name"), ("Class", "classroom"), ("Date", "date")],
                       write=STAFF, select=("classroom",)),
    "invoices": make_crud(FeeInvoice, InvoiceForm, "invoices", "Fees & invoices",
                          [("Student", "student"), ("Title", "title"), ("Amount", "amount"), ("Paid", "paid"),
                           ("Balance", "balance"), ("Due", "due_date"), ("Status", "status_label")],
                          read=("admin", "accountant"), write=("admin", "accountant"),
                          select=("student",), prefetch=("payments",), search=("title", "student__last_name"),
                          extra=("Record payment", "payment_create")),
    "staff": make_crud(User, StaffForm, "staff", "Staff",
                       [("Username", "username"), ("Name", "get_full_name"), ("Role", "get_role_display"),
                        ("Email", "email")]),
}


@login_required
def dashboard(request):
    school = request.school
    if school is None:
        if request.user.is_superuser:
            return redirect("admin:index")
        raise PermissionDenied
    today = timezone.localdate()
    billed = FeeInvoice.objects.filter(school=school).aggregate(t=Sum("amount"))["t"] or 0
    paid = Payment.objects.filter(school=school).aggregate(t=Sum("amount"))["t"] or 0
    marked = Attendance.objects.filter(school=school, date=today)
    return render(request, "school/dashboard.html", {
        "school": school,
        "students": Student.objects.filter(school=school, is_active=True).count(),
        "classes": ClassRoom.objects.filter(school=school).count(),
        "present": marked.filter(status__in=["P", "L"]).count(),
        "marked": marked.count(),
        "outstanding": billed - paid,
        "limit": school.student_limit,
    })


class StudentDetail(RoleRequiredMixin, DetailView):
    roles = STAFF
    template_name = "school/student_detail.html"

    def get_queryset(self):
        return Student.objects.filter(school=self.request.school).select_related("classroom")

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        s = self.object
        att = s.attendance.all()
        total = att.count()
        ctx["results"] = s.results.select_related("exam", "subject").order_by("exam__date", "subject__name")
        ctx["attendance_rate"] = round(100 * att.filter(status__in=["P", "L"]).count() / total) if total else None
        ctx["invoices"] = s.invoices.prefetch_related("payments")
        return ctx


class AttendanceView(RoleRequiredMixin, View):
    roles = STAFF
    template = "school/attendance.html"

    def _context(self, request, data):
        classrooms = ClassRoom.objects.filter(school=request.school)
        try:
            day = parse_date(data.get("date") or "") or timezone.localdate()
        except ValueError:
            day = timezone.localdate()
        ctx = {"classrooms": classrooms, "day": day, "statuses": Attendance.Status.choices, "classroom_id": None}
        cid = _int(data.get("classroom"))
        if cid:
            classroom = get_object_or_404(classrooms, pk=cid)
            students = list(classroom.students.filter(school=request.school, is_active=True))
            existing = dict(Attendance.objects.filter(school=request.school, date=day, student__in=students)
                            .values_list("student_id", "status"))
            for s in students:
                s.current = existing.get(s.id, "P")
            ctx.update(classroom_id=classroom.id, students=students)
        return ctx

    def get(self, request):
        return render(request, self.template, self._context(request, request.GET))

    def post(self, request):
        ctx = self._context(request, request.POST)
        valid = {c for c, _ in Attendance.Status.choices}
        for s in ctx.get("students", []):
            status = request.POST.get(f"status_{s.id}")
            if status in valid:
                Attendance.objects.update_or_create(student=s, date=ctx["day"],
                                                    defaults={"status": status, "school": request.school})
        messages.success(request, f"Attendance saved for {ctx['day']:%d %b %Y}.")
        return render(request, self.template, self._context(request, request.POST))


class ResultsEntryView(RoleRequiredMixin, View):
    roles = STAFF
    template = "school/results_entry.html"

    def _context(self, request, data):
        exams = Exam.objects.filter(school=request.school).select_related("classroom")
        subjects = Subject.objects.filter(school=request.school)
        eid, sid = _int(data.get("exam")), _int(data.get("subject"))
        ctx = {"exams": exams, "subjects": subjects, "exam_id": eid, "subject_id": sid}
        if eid and sid:
            exam, subject = get_object_or_404(exams, pk=eid), get_object_or_404(subjects, pk=sid)
            students = list(Student.objects.filter(school=request.school, classroom=exam.classroom, is_active=True))
            existing = dict(Result.objects.filter(exam=exam, subject=subject).values_list("student_id", "score"))
            for s in students:
                s.score = existing.get(s.id, "")
            ctx.update(exam=exam, subject=subject, students=students)
        return ctx

    def get(self, request):
        return render(request, self.template, self._context(request, request.GET))

    def post(self, request):
        ctx = self._context(request, request.POST)
        saved = 0
        for s in ctx.get("students", []):
            raw = request.POST.get(f"score_{s.id}", "").strip()
            if not raw:
                continue
            try:
                score = Decimal(raw)
                if not Decimal(0) <= score <= Decimal(100):
                    raise InvalidOperation
            except InvalidOperation:
                messages.error(request, f"Invalid score for {s.full_name}: scores must be 0–100.")
                continue
            Result.objects.update_or_create(exam=ctx["exam"], student=s, subject=ctx["subject"],
                                            defaults={"score": score, "school": request.school})
            saved += 1
        if saved:
            messages.success(request, f"Saved {saved} score(s).")
        return render(request, self.template, self._context(request, request.POST))


class PaymentCreate(RoleRequiredMixin, CreateView):
    roles = ("admin", "accountant")
    form_class = PaymentForm
    template_name = "crud/form.html"

    @cached_property
    def invoice(self):
        return get_object_or_404(FeeInvoice.objects.prefetch_related("payments"),
                                 pk=self.kwargs["pk"], school=self.request.school)

    def get_form_kwargs(self):
        kw = super().get_form_kwargs()
        kw.update(school=self.request.school, invoice=self.invoice)
        return kw

    def get_context_data(self, **kw):
        ctx = super().get_context_data(**kw)
        ctx.update(title=f"Record payment – {self.invoice} (balance {self.invoice.balance})",
                   list_url="/invoices/")
        return ctx

    def form_valid(self, form):
        messages.success(self.request, "Payment recorded.")
        return super().form_valid(form)

    def get_success_url(self):
        from django.urls import reverse
        return reverse("invoices_list")
