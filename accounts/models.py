from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = "admin", "School admin"
        TEACHER = "teacher", "Teacher"
        ACCOUNTANT = "accountant", "Accountant"
        STUDENT = "student", "Student"
        PARENT = "parent", "Parent / guardians"


    STAFF_ROLES = (
        "admin"
        "teacher"
        "accountant")

    PORTAL_ROLES = ("student", "parent")


    school = models.ForeignKey("tenants.School", null=True, blank=True,
                               on_delete=models.CASCADE, related_name="users")
    role = models.CharField(max_length=12, choices=Role.choices, default=Role.ADMIN)

    must_change_password = models.BooleanField(default=True)

    def __str__(self):
        return self.get_full_name() or self.username

    phone = models.CharField(max_length=15, blank=True)
