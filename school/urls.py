from django.urls import path
from rest_framework.routers import DefaultRouter

from . import portal, views

router = DefaultRouter()
router.register("classes", views.ClassRoomViewSet, basename="classes")
router.register("subjects", views.SubjectViewSet, basename="subjects")
router.register("students", views.StudentViewSet, basename="students")
router.register("exams", views.ExamViewSet, basename="exams")
router.register("results", views.ResultViewSet, basename="results")
router.register("attendance", views.AttendanceViewSet, basename="attendance")
router.register("invoices", views.InvoiceViewSet, basename="invoices")
router.register("payments", views.PaymentViewSet, basename="payments")
router.register("staff", views.StaffViewSet, basename="staff")
router.register("parents", views.ParentViewSet, basename="parents")
router.register("announcements", views.AnnouncementViewSet, basename="announcements")

urlpatterns = [
    path("dashboard/", views.DashboardView.as_view(), name="dashboard"),
    path("portal/children/", portal.ChildrenView.as_view(), name="portal_children"),
    path("portal/children/<int:pk>/", portal.ChildOverviewView.as_view(), name="portal_child"),
    path("portal/announcements/", portal.AnnouncementsView.as_view(), name="portal_announcements"),
] + router.urls












# from django.urls import path
# from . import views

# urlpatterns = [
#     path("", views.DashboardView, name="dashboard"),
#     path("students/<int:pk>/", views.StudentDetail.as_view(), name="student_detail"),
#     path("attendance/", views.AttendanceView.as_view(), name="attendance"),
#     path("results/", views.ResultsEntryView.as_view(), name="results"),
#     path("invoices/<int:pk>/pay/", views.PaymentCreate.as_view(), name="payment_create"),
# ]

# for slug, v in views.CRUD.items():
#     urlpatterns += [
#         path(f"{slug}/", v.List.as_view(), name=f"{slug}_list"),
#         path(f"{slug}/new/", v.Create.as_view(), name=f"{slug}_create"),
#         path(f"{slug}/<int:pk>/edit/", v.Update.as_view(), name=f"{slug}_update"),
#         path(f"{slug}/<int:pk>/delete/", v.Delete.as_view(), name=f"{slug}_delete"),
#     ]
