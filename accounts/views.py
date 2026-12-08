from django.contrib.auth import login
from django.db import transaction
from django.shortcuts import redirect, render

from tenants.models import School
from .forms import SignupForm
from .models import User


def signup(request):
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        with transaction.atomic():
            school = School.objects.create(name=d["school_name"], slug=d["subdomain"])
            user = User.objects.create_user(
                d["username"], d["email"], d["password"], first_name=d["first_name"],
                last_name=d["last_name"], school=school, role=User.Role.ADMIN)
        login(request, user)
        return redirect("dashboard")
    return render(request, "signup.html", {"form": form})
