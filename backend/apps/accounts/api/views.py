from django.contrib.auth import authenticate
from django.contrib.auth.signals import user_logged_in
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .. import services
from ..email_limit import TOO_MANY_REQUESTS
from .serializers import (
    LoginSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetSerializer,
    SignupConfirmSerializer,
    SignupSerializer,
    UserSerializer,
)


def login_response(user, status_code=status.HTTP_200_OK):
    data = {"token": services.create_api_token(user), "user": UserSerializer(user).data}
    return Response(data, status=status_code)


def too_many_requests():
    return Response(
        {"detail": TOO_MANY_REQUESTS},
        status=status.HTTP_429_TOO_MANY_REQUESTS,
    )


class LoginAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # Giriş denemesi sınırı DRF'nin değil, Django'nun kendi isteğine bakar
        django_request = request._request
        user = authenticate(
            django_request,
            username=serializer.validated_data["email"],
            password=serializer.validated_data["password"],
        )
        if getattr(django_request, "axes_locked_out", False):
            return Response(
                {"detail": "Çok fazla deneme. 15 dakika sonra yeniden dene."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if user is None:
            return Response(
                {"detail": "E-posta veya şifre hatalı."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        # Son giriş zamanını yazar ve yanlış deneme sayacını sıfırlar
        user_logged_in.send(sender=type(user), request=django_request, user=user)
        return login_response(user)


class SignupAPIView(APIView):
    """E-postaya kayıt linki yollar. Link tarayıcıda da çalışır."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not services.request_signup(request, serializer.validated_data["email"]):
            return too_many_requests()
        return Response(status=status.HTTP_202_ACCEPTED)


class SignupConfirmAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SignupConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = services.create_account(**serializer.validated_data)
        if user is None:  # link ikinci kez kullanıldı
            return Response(
                {"detail": "Bu hesap zaten açılmış, giriş yapabilirsin."},
                status=status.HTTP_409_CONFLICT,
            )
        return login_response(user, status.HTTP_201_CREATED)


class LogoutAPIView(APIView):
    def post(self, request):
        request.auth.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeAPIView(APIView):
    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class PasswordChangeAPIView(APIView):
    """Diğer cihazların oturumu kapanır, bu cihaz dönen yeni token ile devam eder."""

    def post(self, request):
        serializer = PasswordChangeSerializer(
            data=request.data, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        services.set_password(request.user, serializer.validated_data["new_password"])
        return Response({"token": services.create_api_token(request.user)})


class PasswordResetAPIView(APIView):
    """Hesap varsa e-postayla link yollar. Link tarayıcıda da çalışır."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data["email"]
        if not services.request_password_reset(request, email):
            return too_many_requests()
        return Response(status=status.HTTP_202_ACCEPTED)


class PasswordResetConfirmAPIView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        services.set_password(user, serializer.validated_data["new_password"])
        services.unlock_login(user)
        return Response(status=status.HTTP_204_NO_CONTENT)
