from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django_filters import rest_framework as df
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_view

from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import IsAuthenticated
from tenants.permissions import RolePermission

from accounts.models import User
from tenants.api import TenantViewSet
from . import serializers as s
from .models import (Announcement, Attendance, ClassRoom, Exam, FeeInvoice, Payment, Result, Student,
                     Subject, Guardianship)

ADMIN = ("admin",)
STAFF = ("admin", "teacher")
FEES = ("admin", "accountant")
ALL = ("admin", "teacher", "accountant")


class ClassRoomViewSet(TenantViewSet):
    queryset = ClassRoom.objects.all()
    serializer_class = s.ClassRoomSerializer
    read_roles, write_roles = STAFF, ADMIN
    select = ("teacher",)
    search_fields = ["name"]


class SubjectViewSet(TenantViewSet):
    queryset = Subject.objects.all()
    serializer_class = s.SubjectSerializer
    read_roles, write_roles = STAFF, ADMIN
    search_fields = ["name", "code"]


class StudentDashboardView(APIView):
    permission_classes = [IsAuthenticated, RolePermission]

    read_roles = ("student",)
    write_roles = ()

    def get(self, request):
        student = Student.objects.get(user=request.user)

        return Response({
            "student": student.full_name,
            "admission_no": student.admission_no,
            "classroom": student.classroom.name,
        })




class StudentViewSet(TenantViewSet):
    queryset = Student.objects.all()
    serializer_class = s.StudentSerializer
    read_roles, write_roles =ALL, ADMIN
    select = ("classroom", "user")
    search_fields = ["first_name", "last_name", "admission_no"]
    filterset_fields = ["classroom", "is_active"]


    @extend_schema(request=s.StudentAccountSerializer, responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["post", "delete"])
    def account(self, request, pk=None):
        """POST: create (or reset the password of) the student's portal login. DELETE: remove it."""
        student = self.get_object()
        if request.method == "DELETE":
            if student.user_id:
                student.user.delete()
            return Response(status=204)
        ser = s.StudentAccountSerializer(data=request.data, context={"student": student})
        ser.is_valid(raise_exception=True)
        created = not student.user_id
        with transaction.atomic():
            user = student.user or User(school=request.user.school, role=User.Role.STUDENT,
                                        first_name=student.first_name, last_name=student.last_name)
            user.username = ser.validated_data["username"]
            user.set_password(ser.validated_data["password"])
            user.save()
            if created:
                student.user = user
                student.save(update_fields=["user"])
        return Response({"username": user.username}, status=201 if created else 200)

    @extend_schema(responses=OpenApiTypes.OBJECT)
    @action(detail=True, methods=["get"])
    def report(self, request, pk=None):
        """Profile with results, attendance rate and (for admins/accountants) invoices."""
        student = self.get_object()
        att = student.attendance.all()
        total = att.count()
        present = att.filter(status__in=["P", "L"]).count()
        results = student.results.select_related("exam", "subject").order_by("exam__date", "subject__name")
        invoices = []
        if request.user.role in FEES:
            qs = student.invoices.select_related("student").prefetch_related("payments")
            invoices = s.InvoiceSerializer(qs, many=True, context=self.get_serializer_context()).data
        return Response({
            "student": self.get_serializer(student).data,
            "attendance_rate": round(100 * present / total) if total else None,
            "results": [{"exam": r.exam.name, "subject": r.subject.name, "score": r.score, "grade": r.grade}
                        for r in results],
            "invoices": invoices,
        })


class ExamViewSet(TenantViewSet):
    queryset = Exam.objects.all()
    serializer_class = s.ExamSerializer
    read_roles, write_roles = STAFF, STAFF
    select = ("classroom",)
    search_fields = ["name"]
    filterset_fields = ["classroom"]


class ResultViewSet(TenantViewSet):
    queryset = Result.objects.all()
    serializer_class = s.ResultSerializer
    read_roles, write_roles = STAFF, STAFF
    select = ("student", "subject", "exam")
    filterset_fields = ["exam", "subject", "student"]

    @extend_schema(request=s.BulkResultsSerializer, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"])
    def bulk(self, request):
        """Upsert one score per student for an exam + subject."""
        ser = s.BulkResultsSerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        return Response({"saved": ser.save(request.user.school)})


class AttendanceFilter(df.FilterSet):
    classroom = df.NumberFilter(field_name="student__classroom")

    class Meta:
        model = Attendance
        fields = ["date", "student", "classroom"]


class AttendanceViewSet(TenantViewSet):
    queryset = Attendance.objects.all()
    serializer_class = s.AttendanceSerializer
    read_roles, write_roles = STAFF, STAFF
    select = ("student",)
    filterset_class = AttendanceFilter

    @extend_schema(request=s.AttendanceMarkSerializer, responses=OpenApiTypes.OBJECT)
    @action(detail=False, methods=["post"])
    def mark(self, request):
        """Record attendance for a whole class on one date."""
        ser = s.AttendanceMarkSerializer(data=request.data, context=self.get_serializer_context())
        ser.is_valid(raise_exception=True)
        return Response({"saved": ser.save(request.user.school)})


class InvoiceViewSet(TenantViewSet):
    queryset = FeeInvoice.objects.all()
    serializer_class = s.InvoiceSerializer
    read_roles = write_roles = FEES
    select = ("student",)
    prefetch = ("payments",)
    search_fields = ["title", "student__first_name", "student__last_name", "student__admission_no"]
    filterset_fields = ["student"]


class PaymentViewSet(TenantViewSet):
    """Payments are append-only (create / delete, no edits)."""
    queryset = Payment.objects.all()
    serializer_class = s.PaymentSerializer
    read_roles = write_roles = FEES
    filterset_fields = ["invoice"]
    http_method_names = ["get", "post", "delete", "head", "options"]


class StaffViewSet(TenantViewSet):
    queryset = User.objects.filter(role__in=User.STAFF_ROLES).order_by("username")
    serializer_class = s.StaffSerializer
    read_roles = write_roles = ADMIN
    search_fields = ["username", "first_name", "last_name", "email"]
    filterset_fields = ["role"]

    def destroy(self, request, *args, **kwargs):
        if self.get_object().pk == request.user.pk:
            raise ValidationError({"detail": "You cannot delete your own account."})
        return super().destroy(request, *args, **kwargs)


class ParentViewSet(TenantViewSet):
    queryset = User.objects.filter(role=User.Role.PARENT).order_by("last_name", "username")
    serializer_class = s.ParentSerializer
    read_roles = write_roles = ADMIN
    prefetch = ("guardianships__student",)
    search_fields = ["username", "first_name", "last_name", "email", "phone"]


class AnnouncementViewSet(TenantViewSet):
    queryset = Announcement.objects.select_related("author")
    serializer_class = s.AnnouncementSerializer
    read_roles = write_roles = STAFF
    search_fields = ["title", "body"]

    def perform_create(self, serializer):
        serializer.save(author=self.request.user)


class DashboardView(APIView):
    read_roles = ALL  # staff dashboard; portal users use /api/portal/
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        school = request.user.school
        today = timezone.localdate()
        marked = Attendance.objects.filter(school=school, date=today)
        data = {
            "students": Student.objects.filter(school=school, is_active=True).count(),
            "classes": ClassRoom.objects.filter(school=school).count(),
            "present_today": marked.filter(status__in=["P", "L"]).count(),
            "marked_today": marked.count(),
            "student_limit": school.student_limit,
            "plan": school.plan,
        }
        if request.user.role in FEES:
            billed = FeeInvoice.objects.filter(school=school).aggregate(t=Sum("amount"))["t"] or 0
            paid = Payment.objects.filter(school=school).aggregate(t=Sum("amount"))["t"] or 0
            data["outstanding_fees"] = billed - paid
        return Response(data)

class PortalDashboardView(APIView):
    read_roles = ("student", "parent")
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        user = request.user
        if user.role == User.Role.STUDENT:
            student = Student.objects.get(user=request.user)
            invoices = FeeInvoice.objects.filter(student=student).aggregate(t=Sum("amount"))["t"] or 0
            paid = Payment.objects.filter(invoice_student=student).aggregate(t=Sum("amount"))["t"] or 0
            return Response({
                "student": student.full_name,
                "admission_no": student.admission_no,
                "classroom": student.classroom.name,
                "outstanding_fees": invoices - paid
            })
        elif user.role == User.Role.PARENT:
            parent = Guardianship.objects.get(user=request.user)
            return Response({
                "parent": parent.full_name,
                "children": [child.full_name for child in parent.children.all()]
            })
