"""Multi-tenancy building blocks for the REST API.

The tenant is the authenticated user's school. Nothing client-supplied (no header, no body field)
can select a different school.
"""
from rest_framework import serializers, viewsets


class CurrentSchool:
    requires_context = True

    def __call__(self, serializer_field):
        return serializer_field.context["request"].user.school

    def __repr__(self):
        return "CurrentSchool()"


class TenantPKField(serializers.PrimaryKeyRelatedField):
    """Related-object field whose choices are limited to the caller's school."""

    def get_queryset(self):
        qs = super().get_queryset()
        request = self.context.get("request")
        if qs is not None and hasattr(qs.model, "school"):
            school_id = getattr(getattr(request, "user", None), "school_id", None)
            qs = qs.filter(school_id=school_id) if school_id else qs.none()
        return qs


class TenantSerializer(serializers.ModelSerializer):
    """`school` is injected server-side; include "school" in Meta.fields so unique-per-school
    constraints are validated and returned as 400s instead of 500s."""
    serializer_related_field = TenantPKField
    school = serializers.HiddenField(default=CurrentSchool())

    def get_unique_together_validators(self):
        validators = super().get_unique_together_validators()
        for v in validators:
            v.message = "A record with these details already exists in your school."
        return validators


class TenantViewSet(viewsets.ModelViewSet):
    read_roles = None
    write_roles = None
    select = ()
    prefetch = ()

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        qs = qs.filter(school=self.request.user.school)
        if self.select:
            qs = qs.select_related(*self.select)
        if self.prefetch:
            qs = qs.prefetch_related(*self.prefetch)
        return qs
