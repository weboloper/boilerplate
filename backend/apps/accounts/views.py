from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.messages.views import SuccessMessageMixin
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from . import services
from .forms import ProfileForm, SignupConfirmForm, SignupForm


def signup(request):
    form = SignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if services.request_signup(request, form.cleaned_data["email"]):
            return redirect("signup_done")
        form.add_error(None, services.TOO_MANY_REQUESTS)
    return render(request, "accounts/signup.html", {"form": form})


def signup_done(request):
    return render(request, "accounts/signup_done.html")


def signup_confirm(request, token):
    """E-postadaki link. Hesap burada, e-posta doğrulandıktan sonra açılır."""
    email = services.get_signup_email(token)
    if email is None:
        return render(request, "accounts/signup_invalid.html")

    form = SignupConfirmForm(request.POST or None, email=email)
    if request.method == "POST" and form.is_valid():
        user = services.create_account(
            email,
            form.cleaned_data["password1"],
            first_name=form.cleaned_data["first_name"],
            last_name=form.cleaned_data["last_name"],
        )
        if user is None:  # link ikinci kez kullanıldı
            return render(request, "accounts/signup_invalid.html")
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return redirect("home")
    return render(request, "accounts/signup_confirm.html", {"form": form})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Bilgilerin kaydedildi.")
        return redirect("profile")
    return render(request, "accounts/profile.html", {"form": form})


class PasswordChangeView(SuccessMessageMixin, auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("home")
    success_message = "Şifren değiştirildi."


class PasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset.html"

    def form_valid(self, form):
        email = form.cleaned_data["email"]
        if not services.request_password_reset(self.request, email):
            form.add_error(None, services.TOO_MANY_REQUESTS)
            return self.form_invalid(form)
        return HttpResponseRedirect(self.get_success_url())


class PasswordResetConfirmView(
    SuccessMessageMixin, auth_views.PasswordResetConfirmView
):
    template_name = "accounts/password_reset_confirm.html"
    success_url = reverse_lazy("login")
    success_message = "Şifren değiştirildi, yeni şifrenle giriş yapabilirsin."

    def form_valid(self, form):
        response = super().form_valid(form)
        services.unlock_login(self.user)
        return response
