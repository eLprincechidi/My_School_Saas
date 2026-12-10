from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils.text import slugify
from rest_framework import serializers

from tenants.models import School
from .models import User


class SchoolSerializer(serializers.ModelSerializer):
    student_limit = serializers.IntegerField(read_only=True, allow_null=True)

    class Meta:
        model = School
        fields = ["id", "name", "slug", "plan", "student_limit"]


class MeSerializer(serializers.ModelSerializer):
    school = SchoolSerializer(read_only=True)

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "role", "school"]


class SignupSerializer(serializers.Serializer):
    school_name = serializers.CharField(max_length=150)
    first_name = serializers.CharField(max_length=150)
    last_name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("That username is taken.")
        return value

    def validate_password(self, value):
        validate_password(value)
        return value

    @transaction.atomic
    def create(self, data):
        base = slugify(data["school_name"])[:40] or "school"
        slug, n = base, 1
        while School.objects.filter(slug=slug).exists():
            n += 1
            slug = f"{base}-{n}"
        school = School.objects.create(name=data["school_name"], slug=slug)
        return User.objects.create_user(
            data["username"], data["email"], data["password"], first_name=data["first_name"],
            last_name=data["last_name"], school=school, role=User.Role.ADMIN)
