from django.db import models

# Max active students per plan (None = unlimited). Hook billing (Paystack/Stripe) to School.plan.
PLAN_LIMITS = {"free": 50, "basic": 300, "premium": None}


class School(models.Model):
    class Plan(models.TextChoices):
        FREE = "free", "Free"
        BASIC = "basic", "Basic"
        PREMIUM = "premium", "Premium"

    name = models.CharField(max_length=150)
    slug = models.SlugField(unique=True, help_text="Subdomain, e.g. 'greenfield' -> greenfield.yourdomain.com")
    plan = models.CharField(max_length=10, choices=Plan.choices, default=Plan.FREE)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def student_limit(self):
        return PLAN_LIMITS[self.plan]

    def __str__(self):
        return self.name


class TenantModel(models.Model):
    """Base for every school-owned table. Always filter by `school`."""
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name="+")

    class Meta:
        abstract = True
