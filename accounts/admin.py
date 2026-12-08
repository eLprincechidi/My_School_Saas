from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from .models import User

@admin.register(User)
class SchoolUserAdmin(UserAdmin):
    list_display = ("username", "email", "school", "role", "is_staff")
    list_filter = ("school", "role")
    fieldsets = UserAdmin.fieldsets + (("School", {"fields": ("school", "role")}),)
