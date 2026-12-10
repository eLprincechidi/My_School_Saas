






































































# from django import forms
# from django.contrib.auth.password_validation import validate_password
# from django.utils.text import slugify

# from tenants.middleware import RESERVED
# from tenants.models import School
# from .models import User


# class SignupForm(forms.Form):
#     school_name = forms.CharField(max_length=150)
#     subdomain = forms.CharField(max_length=50, help_text="Your school's address: <subdomain>.yourdomain.com")
#     first_name = forms.CharField(max_length=60)
#     last_name = forms.CharField(max_length=60)
#     email = forms.EmailField()
#     username = forms.CharField(max_length=150)
#     password = forms.CharField(widget=forms.PasswordInput)

#     def clean_subdomain(self):
#         slug = slugify(self.cleaned_data["subdomain"])
#         if not slug or slug in RESERVED or School.objects.filter(slug=slug).exists():
#             raise forms.ValidationError("That subdomain is not available.")
#         return slug

#     def clean_username(self):
#         u = self.cleaned_data["username"]
#         if User.objects.filter(username__iexact=u).exists():
#             raise forms.ValidationError("That username is taken.")
#         return u

#     def clean_password(self):
#         validate_password(self.cleaned_data["password"])
#         return self.cleaned_data["password"]
