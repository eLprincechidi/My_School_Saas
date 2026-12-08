from django import forms


class TenantModelForm(forms.ModelForm):
    """ModelForm that stamps the school on the instance and limits every FK choice to that school."""

    def __init__(self, *args, school=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.school = school
        if school is not None and not getattr(self.instance, "school_id", None):
            self.instance.school = school
        for f in self.fields.values():
            if isinstance(f, forms.ModelChoiceField) and hasattr(f.queryset.model, "school"):
                f.queryset = f.queryset.filter(school=school)
            if isinstance(f, forms.DateField):
                f.widget = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")

    def _get_validation_exclusions(self):
        # Make (school, x) unique constraints validate with a friendly form error.
        exclude = super()._get_validation_exclusions()
        exclude.discard("school")
        return exclude
