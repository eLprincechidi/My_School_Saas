from django.contrib import admin
from . import models

for m in (models.ClassRoom, models.Subject, models.AdmissionSequence, models.Attendance,
          models.Exam, models.Result, models.FeeInvoice, models.Payment, models.Guardianship, models.Announcement):
    admin.site.register(m)
