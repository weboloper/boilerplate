from django import forms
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

    class Meta:
        model = User
        fields = ["first_name", "last_name"]

    def __init__(self, *args, email, **kwargs):
        # Şifre e-postaya benziyorsa reddedilsin
        super().__init__(*args, instance=User(email=email), **kwargs)
