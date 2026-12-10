from django.contrib import admin
from .models import School
from school.models import Student


@admin.register(School)
class SchoolAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "plan", "is_active", "created_at")
    list_filter = ("plan", "is_active")
    search_fields = ("name", "slug")


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ("admission_no", "first_name", "last_name", "classroom", "is_active")
    list_filter = ("classroom", "is_active")
    search_fields = ("admission_no", "first_name")