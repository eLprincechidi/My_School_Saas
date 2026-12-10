from django.contrib import admin
from . import models

for m in (models.ClassRoom, models.Subject, models.Student, models.AdmissionSequence, models.Attendance,
          models.Exam, models.Result, models.FeeInvoice, models.Payment):
    admin.site.register(m)
