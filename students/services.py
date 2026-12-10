
import secrets

from django.contrib.auth import get_user_model
from django.db import transaction

from school.models import Student

User = get_user_model()


@transaction.atomic
def onboard_student(student_data):

    # Create student and generate admission number
    student = Student.objects.create(**student_data)

    # Generate temporary password
    temporary_password = secrets.token_urlsafe(10)

    # Create student login account
    user = User.objects.create_user(
        username=student.admission_no,
        password=temporary_password,
        school=student.school,
        role=User.Role.STUDENT,
        must_change_password=True,
        first_name=student.first_name,
        last_name=student.last_name,
    )

    # Link account to student
    student.user = user
    student.save(update_fields=["user"])

    return student, temporary_password
