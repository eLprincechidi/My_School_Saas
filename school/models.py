from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

from tenants.models import TenantModel


def letter_grade(score):
    for cutoff, grade in ((70, "A"), (60, "B"), (50, "C"), (40, "D")):
        if score >= cutoff:
            return grade
    return "F"


class ClassRoom(TenantModel):
    name = models.CharField(max_length=50)
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="classes", verbose_name="Class teacher")

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["school", "name"], name="uniq_class_per_school")]

    def __str__(self):
        return self.name


class Subject(TenantModel):
    name = models.CharField(max_length=80)
    code = models.CharField(max_length=15, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["school", "name"], name="uniq_subject_per_school")]

    def __str__(self):
        return self.name


class Student(TenantModel):
    admission_no = models.CharField(max_length=30)
    first_name = models.CharField(max_length=60)
    last_name = models.CharField(max_length=60)
    classroom = models.ForeignKey(ClassRoom, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="students", verbose_name="Class")
    date_of_birth = models.DateField(null=True, blank=True)
    guardian_name = models.CharField(max_length=120, blank=True)
    guardian_phone = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["last_name", "first_name"]
        constraints = [models.UniqueConstraint(fields=["school", "admission_no"], name="uniq_admission_per_school")]

    @property
    def full_name(self):
        return f"{self.first_name} {self.last_name}"

    def __str__(self):
        return f"{self.admission_no} – {self.full_name}"


class Attendance(TenantModel):
    class Status(models.TextChoices):
        PRESENT = "P", "Present"
        ABSENT = "A", "Absent"
        LATE = "L", "Late"
        EXCUSED = "E", "Excused"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField()
    status = models.CharField(max_length=1, choices=Status.choices, default=Status.PRESENT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "date"], name="uniq_attendance_per_day")]


class Exam(TenantModel):
    name = models.CharField(max_length=100, help_text="e.g. First Term Exam")
    classroom = models.ForeignKey(ClassRoom, on_delete=models.CASCADE, related_name="exams", verbose_name="Class")
    date = models.DateField(default=timezone.localdate)

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return f"{self.name} ({self.classroom})"


class Result(TenantModel):
    exam = models.ForeignKey(Exam, on_delete=models.CASCADE, related_name="results")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="results")
    subject = models.ForeignKey(Subject, on_delete=models.CASCADE, related_name="results")
    score = models.DecimalField(max_digits=5, decimal_places=2,
                                validators=[MinValueValidator(0), MaxValueValidator(100)])

    class Meta:
        constraints = [models.UniqueConstraint(fields=["exam", "student", "subject"], name="uniq_result")]

    @property
    def grade(self):
        return letter_grade(self.score)


class FeeInvoice(TenantModel):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="invoices")
    title = models.CharField(max_length=120, help_text="e.g. Term 1 tuition")
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0)])
    due_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def paid(self):
        return sum(p.amount for p in self.payments.all())

    @property
    def balance(self):
        return self.amount - self.paid

    @property
    def status_label(self):
        if self.balance <= 0:
            return "Paid"
        if self.due_date < timezone.localdate():
            return "Overdue"
        return "Partial" if self.paid > 0 else "Unpaid"

    def __str__(self):
        return f"{self.title} – {self.student.full_name}"


class Payment(TenantModel):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        TRANSFER = "transfer", "Bank transfer"
        CARD = "card", "Card"

    invoice = models.ForeignKey(FeeInvoice, on_delete=models.CASCADE, related_name="payments")
    amount = models.DecimalField(max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)])
    method = models.CharField(max_length=10, choices=Method.choices, default=Method.CASH)
    paid_on = models.DateField(default=timezone.localdate)
    reference = models.CharField(max_length=80, blank=True)
