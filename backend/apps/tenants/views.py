from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.accounts.email_limit import TOO_MANY_REQUESTS
from apps.accounts.forms import SignupConfirmForm
from apps.accounts.services import create_account

from . import services
from .decorators import manager_required, tenant_required
from .forms import InvitationForm, OrganizationForm, RoleForm
from .resolver import select_organization

LAST_OWNER = "Organizasyonun en az bir sahibi olmalı. Önce başka birini sahip yap."


@login_required
def organization_create(request):
    form = OrganizationForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        organization = services.create_organization(
            request.user, form.cleaned_data["name"]
        )
        select_organization(request, organization.pk)
        messages.success(request, f"{organization} açıldı.")
        return redirect("home")
    return render(request, "tenants/create.html", {"form": form})


@login_required
@require_POST
def organization_switch(request, pk):
    if not select_organization(request, pk):
        raise Http404
    return redirect("home")


@tenant_required
def member_list(request):
    """Üyeler ve bekleyen davetler. Davet etme formu yalnızca yetkiliye görünür."""
    membership = request.membership
    organization = membership.organization
    context = {"members": organization.memberships.select_related("user")}
    if membership.assignable_roles:
        form = InvitationForm(request.POST or None, membership=membership)
        if request.method == "POST" and form.is_valid():
            if services.invite(request, **form.cleaned_data):
                messages.success(request, "Davet gönderildi.")
                return redirect("tenants:members")
            form.add_error(None, TOO_MANY_REQUESTS)
        context |= {"form": form, "invitations": organization.invitations.all()}
    elif request.method == "POST":
        raise PermissionDenied
    for member in context["members"]:
        member.is_manageable = membership.can_manage(member)
    return render(request, "tenants/members.html", context)


@manager_required
@require_POST
def member_role(request, pk):
    member = get_object_or_404(request.membership.organization.memberships, pk=pk)
    form = RoleForm(request.POST, membership=request.membership)
    if not request.membership.can_manage(member) or not form.is_valid():
        raise PermissionDenied
    try:
        services.change_role(member, form.cleaned_data["role"])
    except services.LastOwnerError:
        messages.error(request, LAST_OWNER)
    else:
        messages.success(request, "Rol değiştirildi.")
    return redirect("tenants:members")


@tenant_required
@require_POST
def member_remove(request, pk):
    """Üyeyi çıkarır. Kişinin kendisiyse organizasyondan ayrılır."""
    member = get_object_or_404(request.membership.organization.memberships, pk=pk)
    is_self = member == request.membership
    if not is_self and not request.membership.can_manage(member):
        raise PermissionDenied
    try:
        services.remove_member(member)
    except services.LastOwnerError:
        messages.error(request, LAST_OWNER)
        return redirect("tenants:members")
    if is_self:
        messages.success(
            request, f"{request.membership.organization} ekibinden ayrıldın."
        )
        return redirect("home")
    messages.success(request, "Üye çıkarıldı.")
    return redirect("tenants:members")


@manager_required
@require_POST
def invitation_cancel(request, pk):
    get_object_or_404(request.membership.organization.invitations, pk=pk).delete()
    messages.success(request, "Davet iptal edildi.")
    return redirect("tenants:members")


def invitation(request, token):
    """E-postadaki davet linki. Hesabı olmayan burada hesap açar, olan giriş yapar."""
    invitation = services.get_invitation(token)
    if invitation is None:
        return render(request, "tenants/invitation_invalid.html")
    context = {"invitation": invitation}

    if request.user.is_authenticated:
        if request.user.email != invitation.email:
            return render(request, "tenants/invitation_other_account.html", context)
        if request.method == "POST":
            return _join(request, invitation, request.user)
        return render(request, "tenants/invitation.html", context)

    if get_user_model().objects.filter(email=invitation.email).exists():
        return redirect_to_login(request.path)

    form = SignupConfirmForm(
        request.POST or None, email=invitation.email, ask_organization=False
    )
    if request.method == "POST" and form.is_valid():
        user = create_account(**form.get_account_fields(), invitation=invitation)
        if user is None:  # davet ya da hesap bu arada kullanıldı
            return render(request, "tenants/invitation_invalid.html")
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        select_organization(request, invitation.organization_id)
        return redirect("home")
    return render(request, "accounts/signup_confirm.html", {**context, "form": form})


def _join(request, invitation, user):
    if not services.accept_invitation(invitation, user):
        return render(request, "tenants/invitation_invalid.html")
    select_organization(request, invitation.organization_id)
    messages.success(request, f"{invitation.organization} ekibine katıldın.")
    return redirect("home")
