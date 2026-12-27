from django.contrib.auth.views import LoginView, LogoutView, PasswordResetDoneView
from django.urls import path

from .views import (
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetView,
    profile,
    signup,
    signup_confirm,
    signup_done,
)

urlpatterns = [
    path("signup/", signup, name="signup"),
    path("signup/done/", signup_done, name="signup_done"),
    path("signup/<token>/", signup_confirm, name="signup_confirm"),
    path(
        "login/", LoginView.as_view(template_name="accounts/login.html"), name="login"
    ),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("profile/", profile, name="profile"),
    path("password-change/", PasswordChangeView.as_view(), name="password_change"),
    path("password-reset/", PasswordResetView.as_view(), name="password_reset"),
    path(
        "password-reset/done/",
        PasswordResetDoneView.as_view(
            template_name="accounts/password_reset_done.html"
        ),
        name="password_reset_done",
    ),
    path(
        "password-reset/<uidb64>/<token>/",
        PasswordResetConfirmView.as_view(),
        name="password_reset_confirm",
    ),
]
