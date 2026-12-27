from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from ..models import User
from ..services import get_signup_email, get_user_from_reset_link

INVALID_LINK = "Link geçersiz veya süresi dolmuş."


def check_password_rules(field, password, user):
    try:
        validate_password(password, user)
    except DjangoValidationError as error:
        raise serializers.ValidationError({field: error.messages}) from error


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name"]
        read_only_fields = ["email"]


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(trim_whitespace=False)


class SignupSerializer(serializers.Serializer):
    email = serializers.EmailField()


class SignupConfirmSerializer(serializers.ModelSerializer):
    """token, e-postadaki kayıt linkinin son parçasıdır."""

    token = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)
    organization_name = serializers.CharField(max_length=100, required=False)

    class Meta:
        model = User
        fields = ["token", "password", "first_name", "last_name", "organization_name"]

    def validate(self, attrs):
        attrs["email"] = get_signup_email(attrs.pop("token"))
        if attrs["email"] is None:
            raise serializers.ValidationError({"token": INVALID_LINK})
        user = User(
            email=attrs["email"],
            first_name=attrs.get("first_name", ""),
            last_name=attrs.get("last_name", ""),
        )
        check_password_rules("password", attrs["password"], user)
        return attrs


class PasswordChangeSerializer(serializers.Serializer):
    old_password = serializers.CharField(trim_whitespace=False)
    new_password = serializers.CharField(trim_whitespace=False)

    def validate_old_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Mevcut şifre yanlış.")
        return value

    def validate_new_password(self, value):
        validate_password(value, self.context["request"].user)
        return value


class PasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """uid ve token, e-postadaki linkin son iki parçasıdır."""

    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(trim_whitespace=False)

    def validate(self, attrs):
        user = get_user_from_reset_link(attrs["uid"], attrs["token"])
        if user is None:
            raise serializers.ValidationError({"token": INVALID_LINK})
        check_password_rules("new_password", attrs["new_password"], user)
        attrs["user"] = user
        return attrs
