from django import forms
from django.conf import settings
from django.contrib.auth.forms import BaseUserCreationForm

from .models import User


class SignupForm(forms.Form):
    email = forms.EmailField(
        label="E-posta",
        max_length=254,
        widget=forms.EmailInput(attrs={"autocomplete": "email"}),
    )


class ProfileForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["first_name", "last_name"]


class SignupConfirmForm(BaseUserCreationForm):
    """Şifre kurallarını Django'nun hazır formundan alır."""

    organization_name = forms.CharField(label="Organizasyon adı", max_length=100)
    field_order = ["first_name", "last_name", "organization_name"]

    class Meta:
        model = User
        fields = ["first_name", "last_name"]

    def __init__(self, *args, email, ask_organization=True, **kwargs):
        # Şifre e-postaya benziyorsa reddedilsin
        super().__init__(*args, instance=User(email=email), **kwargs)
        if not (ask_organization and settings.MULTI_TENANT):
            del self.fields["organization_name"]

    def get_account_fields(self):
        """create_account'a verilecek değerler."""
        data = {**self.cleaned_data, "email": self.instance.email}
        data["password"] = data.pop("password1")
        del data["password2"]
        return data
