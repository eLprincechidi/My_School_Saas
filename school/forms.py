from django import forms

from accounts.models import User
from tenants.forms import TenantModelForm
from .models import ClassRoom, Exam, FeeInvoice, Payment, Student, Subject


class ClassRoomForm(TenantModelForm):
    class Meta:
        model = ClassRoom
        fields = ["name", "teacher"]

    def __init__(self, *a, **kw):
        super().__init__(*a, **kw)
        self.fields["teacher"].queryset = self.fields["teacher"].queryset.filter(role=User.Role.TEACHER)


class SubjectForm(TenantModelForm):
    class Meta:
        model = Subject
        fields = ["name", "code"]


class StudentForm(TenantModelForm):
    class Meta:
        model = Student
        fields = ["admission_no", "first_name", "last_name", "classroom", "date_of_birth",
                  "guardian_name", "guardian_phone", "is_active"]


class ExamForm(TenantModelForm):
    class Meta:
        model = Exam
        fields = ["name", "classroom", "date"]


class InvoiceForm(TenantModelForm):
    class Meta:
        model = FeeInvoice
        fields = ["student", "title", "amount", "due_date"]


class PaymentForm(TenantModelForm):
    class Meta:
        model = Payment
        fields = ["amount", "method", "paid_on", "reference"]

    def __init__(self, *a, invoice=None, **kw):
        super().__init__(*a, **kw)
        self.invoice = invoice
        self.instance.invoice = invoice

    def clean_amount(self):
        amount = self.cleaned_data["amount"]
        if amount > self.invoice.balance:
            raise forms.ValidationError(f"Amount exceeds the outstanding balance ({self.invoice.balance}).")
        return amount


class StaffForm(TenantModelForm):
    password = forms.CharField(widget=forms.PasswordInput, required=False,
                               help_text="Required for new staff; leave blank to keep the current password.")

    class Meta:
        model = User
        fields = ["username", "first_name", "last_name", "email", "role"]

    def clean_password(self):
        pw = self.cleaned_data["password"]
        if not self.instance.pk and not pw:
            raise forms.ValidationError("Set a password for the new staff member.")
        return pw

    def save(self, commit=True):
        user = super().save(commit=False)
        if self.cleaned_data.get("password"):
            user.set_password(self.cleaned_data["password"])
        if commit:
            user.save()
        return user
