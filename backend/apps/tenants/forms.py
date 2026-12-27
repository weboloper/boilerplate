from django import forms

from .models import Organization


class OrganizationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = ["name"]


class RoleForm(forms.Form):
    role = forms.ChoiceField(label="Rol")

    def __init__(self, *args, membership, **kwargs):
        super().__init__(*args, **kwargs)
        self.membership = membership
        self.fields["role"].choices = [
            (role.value, role.label) for role in membership.assignable_roles
        ]


class InvitationForm(RoleForm):
    email = forms.EmailField(label="E-posta", max_length=254)
    field_order = ["email", "role"]

    def clean_email(self):
        email = self.cleaned_data["email"]
        if self.membership.organization.members.filter(email__iexact=email).exists():
            raise forms.ValidationError("Bu kişi zaten üye.")
        return email
