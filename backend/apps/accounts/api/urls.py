from django.urls import path

from . import views

urlpatterns = [
    path("signup/", views.SignupAPIView.as_view()),
    path("signup/confirm/", views.SignupConfirmAPIView.as_view()),
    path("login/", views.LoginAPIView.as_view()),
    path("logout/", views.LogoutAPIView.as_view()),
    path("me/", views.MeAPIView.as_view()),
    path("password-change/", views.PasswordChangeAPIView.as_view()),
    path("password-reset/", views.PasswordResetAPIView.as_view()),
    path("password-reset/confirm/", views.PasswordResetConfirmAPIView.as_view()),
]
