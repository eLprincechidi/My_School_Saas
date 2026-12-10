from decimal import Decimal

from django.db import transaction
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from accounts.models import User
from tenants.api import TenantPKField, TenantSerializer
from .models import (Announcement, Attendance, ClassRoom, Exam, FeeInvoice, Guardianship, Payment, Result,
                     Student, Subject)


class ClassRoomSerializer(TenantSerializer):
    teacher = TenantPKField(queryset=User.objects.filter(role=User.Role.TEACHER), allow_null=True, required=False)
    teacher_name = serializers.SerializerMethodField()

    class Meta:
        model = ClassRoom
        fields = ["id", "name", "teacher", "teacher_name", "school"]

    def get_teacher_name(self, obj):
        return str(obj.teacher) if obj.teacher_id else None


class SubjectSerializer(TenantSerializer):
    class Meta:
        model = Subject
        fields = ["id", "name", "code", "school"]


class StudentSerializer(TenantSerializer):
    full_name = serializers.CharField(read_only=True)
    classroom_name = serializers.SerializerMethodField()
    username = serializers.SerializerMethodField()
    has_account = serializers.SerializerMethodField()

    class Meta:
        model = Student
        fields = ["id", "admission_no", "first_name", "last_name", "full_name", "classroom", "classroom_name",
                  "date_of_birth", "guardian_name", "guardian_phone", "is_active", "username", "has_account",
                  "school"]

    def get_username(self, obj):
        return obj.user.username if obj.user_id else None

    def get_has_account(self, obj):
        return obj.user_id is not None

    def get_classroom_name(self, obj):
        return obj.classroom.name if obj.classroom_id else None

    def validate(self, attrs):
        school = self.context["request"].user.school
        limit = school.student_limit
        was_active = self.instance.is_active if self.instance else False
        will_be_active = attrs.get("is_active", self.instance.is_active if self.instance else True)
        if limit is not None and will_be_active and not was_active:
            if Student.objects.filter(school=school, is_active=True).count() >= limit:
                raise serializers.ValidationError(
                    f"Your {school.get_plan_display()} plan allows {limit} active students. Upgrade to add more.")
        return attrs


class ExamSerializer(TenantSerializer):
    classroom_name = serializers.SerializerMethodField()

    class Meta:
        model = Exam
        fields = ["id", "name", "classroom", "classroom_name", "date", "school"]

    def get_classroom_name(self, obj):
        return obj.classroom.name


class ResultSerializer(TenantSerializer):
    grade = serializers.CharField(read_only=True)
    student_name = serializers.SerializerMethodField()
    subject_name = serializers.SerializerMethodField()

    class Meta:
        model = Result
        fields = ["id", "exam", "student", "student_name", "subject", "subject_name", "score", "grade", "school"]

    def get_student_name(self, obj):
        return obj.student.full_name

    def get_subject_name(self, obj):
        return obj.subject.name

    def validate(self, attrs):
        exam = attrs.get("exam") or self.instance.exam
        student = attrs.get("student") or self.instance.student
        if student.classroom_id != exam.classroom_id:
            raise serializers.ValidationError("This student is not in the exam's class.")
        return attrs


class ScoreItemSerializer(serializers.Serializer):
    student = TenantPKField(queryset=Student.objects.all())
    score = serializers.DecimalField(max_digits=5, decimal_places=2, min_value=Decimal(0), max_value=Decimal(100))


class BulkResultsSerializer(serializers.Serializer):
    exam = TenantPKField(queryset=Exam.objects.all())
    subject = TenantPKField(queryset=Subject.objects.all())
    scores = ScoreItemSerializer(many=True, allow_empty=False)

    def validate(self, data):
        for item in data["scores"]:
            if item["student"].classroom_id != data["exam"].classroom_id:
                raise serializers.ValidationError(f"{item['student'].full_name} is not in this exam's class.")
        return data

    @transaction.atomic
    def save(self, school):
        saved = 0
        for item in self.validated_data["scores"]:
            Result.objects.update_or_create(
                exam=self.validated_data["exam"], subject=self.validated_data["subject"], student=item["student"],
                defaults={"score": item["score"], "school": school})
            saved += 1
        return saved


class AttendanceSerializer(TenantSerializer):
    student_name = serializers.SerializerMethodField()

    class Meta:
        model = Attendance
        fields = ["id", "student", "student_name", "date", "status", "school"]

    def get_student_name(self, obj):
        return obj.student.full_name


class AttendanceRecordSerializer(serializers.Serializer):
    student = TenantPKField(queryset=Student.objects.all())
    status = serializers.ChoiceField(choices=Attendance.Status.choices)


class AttendanceMarkSerializer(serializers.Serializer):
    classroom = TenantPKField(queryset=ClassRoom.objects.all())
    date = serializers.DateField()
    records = AttendanceRecordSerializer(many=True, allow_empty=False)

    def validate(self, data):
        for r in data["records"]:
            if r["student"].classroom_id != data["classroom"].id:
                raise serializers.ValidationError(f"{r['student'].full_name} is not in this class.")
        return data

    @transaction.atomic
    def save(self, school):
        for r in self.validated_data["records"]:
            Attendance.objects.update_or_create(
                student=r["student"], date=self.validated_data["date"],
                defaults={"status": r["status"], "school": school})
        return len(self.validated_data["records"])


class InvoiceSerializer(TenantSerializer):
    student_name = serializers.SerializerMethodField()
    paid = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    balance = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    status = serializers.CharField(source="status_label", read_only=True)

    class Meta:
        model = FeeInvoice
        fields = ["id", "student", "student_name", "title", "amount", "due_date", "paid", "balance", "status",
                  "created_at", "school"]

    def get_student_name(self, obj):
        return obj.student.full_name


class PaymentSerializer(TenantSerializer):
    class Meta:
        model = Payment
        fields = ["id", "invoice", "amount", "method", "paid_on", "reference", "school"]

    def create(self, data):
        with transaction.atomic():
            # Lock the invoice row so two simultaneous payments cannot overpay it.
            invoice = FeeInvoice.objects.select_for_update().get(pk=data["invoice"].pk)
            if data["amount"] > invoice.balance:
                raise serializers.ValidationError({"amount": f"Amount exceeds the outstanding balance ({invoice.balance})."})
            return super().create(data)


class AccountSerializer(TenantSerializer):
    """Shared create/update for logins managed by a school admin (password is write-only and hashed)."""
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)

    def validate_password(self, value):
        if value:
            validate_password(value)
        return value

    def validate(self, attrs):
        if not self.instance and not attrs.get("password"):
            raise serializers.ValidationError({"password": "Set a password for the new account."})
        return attrs

    def create(self, data):
        password = data.pop("password")
        user = User(**data)
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, data):
        password = data.pop("password", "")
        for k, v in data.items():
            setattr(instance, k, v)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class StaffSerializer(AccountSerializer):
    role = serializers.ChoiceField(choices=[(v, l) for v, l in User.Role.choices if v in User.STAFF_ROLES])

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "role", "password", "school"]


class ParentSerializer(AccountSerializer):
    children = serializers.SerializerMethodField()
    child_ids = TenantPKField(queryset=Student.objects.all(), many=True, write_only=True, required=False)

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "phone", "password", "children",
                  "child_ids", "school"]

    def get_children(self, obj):
        return [{"id": g.student_id, "name": g.student.full_name} for g in obj.guardianships.all()]

    def _sync(self, user, students):
        Guardianship.objects.filter(parent=user).exclude(student__in=students).delete()
        existing = set(Guardianship.objects.filter(parent=user).values_list("student_id", flat=True))
        Guardianship.objects.bulk_create([
            Guardianship(school=user.school, parent=user, student=st) for st in students if st.id not in existing])

    @transaction.atomic
    def create(self, data):
        ids = data.pop("child_ids", [])
        data["role"] = User.Role.PARENT
        user = super().create(data)
        self._sync(user, ids)
        return user

    @transaction.atomic
    def update(self, instance, data):
        ids = data.pop("child_ids", None)
        user = super().update(instance, data)
        if ids is not None:
            self._sync(user, ids)
        return user


class StudentAccountSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)

    def validate_username(self, value):
        qs = User.objects.filter(username__iexact=value)
        if self.context["student"].user_id:
            qs = qs.exclude(pk=self.context["student"].user_id)
        if qs.exists():
            raise serializers.ValidationError("That username is taken.")
        return value

    def validate_password(self, value):
        validate_password(value)
        return value


class AnnouncementSerializer(TenantSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = Announcement
        fields = ["id", "title", "body", "audience", "author_name", "created_at", "school"]

    def get_author_name(self, obj):
        return str(obj.author) if obj.author_id else None
