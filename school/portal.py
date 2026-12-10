from collections import Counter
from decimal import Decimal

from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Announcement, Attendance, Student, letter_grade

PORTAL = ("student", "parent")


def money(x):
    """Fixed 2-decimal string, matching how the rest of the API serialises decimals."""
    return f"{Decimal(x):.2f}"


class PortalView(APIView):
    read_roles = PORTAL
    write_roles = ()  # portal users can never write

    def children(self):
        u = self.request.user
        qs = Student.objects.filter(school=u.school)
        return qs.filter(user=u) if u.role == "student" else qs.filter(guardianships__parent=u)


class ChildrenView(PortalView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response([{"id": s.id, "full_name": s.full_name, "admission_no": s.admission_no,
                          "classroom_name": s.classroom.name if s.classroom_id else None}
                         for s in self.children().select_related("classroom").order_by("first_name")])


class ChildOverviewView(PortalView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request, pk):
        student = get_object_or_404(self.children().select_related("classroom__teacher"), pk=pk)

        exams = {}
        for r in student.results.select_related("exam", "subject").order_by("-exam__date", "exam_id", "subject__name"):
            g = exams.setdefault(r.exam_id, {"exam": r.exam.name, "date": r.exam.date, "entries": [], "total": Decimal(0)})
            g["entries"].append({"subject": r.subject.name, "score": money(r.score), "grade": r.grade})
            g["total"] += r.score
        results = []
        for g in exams.values():
            avg = round(g.pop("total") / len(g["entries"]), 2)
            results.append({**g, "average": money(avg), "grade": letter_grade(avg)})

        records = list(student.attendance.order_by("-date")[:200])
        counts = Counter(a.status for a in records)
        counted = len(records)
        attendance = {
            "counts": {code: counts.get(code, 0) for code, _ in Attendance.Status.choices},
            "rate": round(100 * (counts["P"] + counts["L"]) / counted) if counted else None,
            "recent": [{"date": a.date, "status": a.status} for a in records[:30]],
        }

        invoices, billed, paid = [], Decimal(0), Decimal(0)
        for inv in student.invoices.prefetch_related("payments"):
            billed += inv.amount
            paid += inv.paid
            invoices.append({
                "id": inv.id, "title": inv.title, "amount": money(inv.amount), "paid": money(inv.paid),
                "balance": money(inv.balance),
                "due_date": inv.due_date, "status": inv.status_label,
                "payments": [{"paid_on": p.paid_on, "amount": money(p.amount), "method": p.get_method_display(),
                              "reference": p.reference} for p in inv.payments.all()],
            })

        teacher = student.classroom.teacher if student.classroom_id else None
        return Response({
            "student": {"id": student.id, "full_name": student.full_name, "admission_no": student.admission_no,
                        "classroom_name": student.classroom.name if student.classroom_id else None,
                        "class_teacher": str(teacher) if teacher else None},
            "results": results,
            "attendance": attendance,
            "fees": {"billed": money(billed), "paid": money(paid), "balance": money(billed - paid), "invoices": invoices},
        })


class AnnouncementsView(PortalView):
    @extend_schema(responses=OpenApiTypes.OBJECT)
    def get(self, request):
        audience = "students" if request.user.role == "student" else "parents"
        qs = (Announcement.objects.filter(school=request.user.school)
              .filter(Q(audience="all") | Q(audience=audience)).select_related("author")[:50])
        return Response([{"id": a.id, "title": a.title, "body": a.body, "created_at": a.created_at,
                          "author_name": str(a.author) if a.author_id else None} for a in qs])
