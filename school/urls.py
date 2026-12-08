from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("students/<int:pk>/", views.StudentDetail.as_view(), name="student_detail"),
    path("attendance/", views.AttendanceView.as_view(), name="attendance"),
    path("results/", views.ResultsEntryView.as_view(), name="results"),
    path("invoices/<int:pk>/pay/", views.PaymentCreate.as_view(), name="payment_create"),
]

for slug, v in views.CRUD.items():
    urlpatterns += [
        path(f"{slug}/", v.List.as_view(), name=f"{slug}_list"),
        path(f"{slug}/new/", v.Create.as_view(), name=f"{slug}_create"),
        path(f"{slug}/<int:pk>/edit/", v.Update.as_view(), name=f"{slug}_update"),
        path(f"{slug}/<int:pk>/delete/", v.Delete.as_view(), name=f"{slug}_delete"),
    ]
