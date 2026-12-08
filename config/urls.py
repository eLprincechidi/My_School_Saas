from django.contrib import admin
from django.urls import include, path
from accounts.views import signup

urlpatterns = [
    path("admin/", admin.site.urls),
    path("accounts/", include("django.contrib.auth.urls")),
    path("signup/", signup, name="signup"),
    path("", include("school.urls")),
]
