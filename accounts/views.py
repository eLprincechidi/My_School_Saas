from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .serializers import MeSerializer, SignupSerializer


class SignupView(APIView):
    """Create a school and its first admin; returns JWT tokens and the profile."""
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "signup"
    serializer_class = SignupSerializer

    def post(self, request):
        s = SignupSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.save()
        refresh = RefreshToken.for_user(user)
        return Response({"access": str(refresh.access_token), "refresh": str(refresh),
                         "user": MeSerializer(user).data}, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"


class MeView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = MeSerializer

    def get(self, request):
        if not request.user.school_id:
            return Response({"detail": "This account is not attached to a school."}, status=403)
        return Response(MeSerializer(request.user).data)






































# from django.contrib.auth import login
# from django.db import transaction
# from django.shortcuts import redirect, render

# from tenants.models import School
# from .forms import SignupForm
# from .models import User


# def signup(request):
#     form = SignupForm(request.POST or None)
#     if request.method == "POST" and form.is_valid():
#         d = form.cleaned_data
#         with transaction.atomic():
#             school = School.objects.create(name=d["school_name"], slug=d["subdomain"])
#             user = User.objects.create_user(
#                 d["username"], d["email"], d["password"], first_name=d["first_name"],
#                 last_name=d["last_name"], school=school, role=User.Role.ADMIN)
#         login(request, user)
#         return redirect("dashboard")
#     return render(request, "signup.html", {"form": form})
