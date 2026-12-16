"""Serializers for account registration, JWT authentication, and profile APIs."""

from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from apps.accounts.models import User, UserRole
from apps.accounts.services import SELF_REGISTRATION_ROLES


class UserSerializer(serializers.ModelSerializer):
    """Read serializer representing an authenticated platform user."""

    class Meta:
        model = User
        fields = (
            "id",
            "email",
            "full_name",
            "phone_number",
            "role",
            "is_verified",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "email",
            "role",
            "is_verified",
            "created_at",
            "updated_at",
        )


class RegisterSerializer(serializers.Serializer):
    """Input serializer for public user registration."""

    email = serializers.EmailField(max_length=255)
    full_name = serializers.CharField(max_length=150)
    phone_number = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    role = serializers.ChoiceField(
        choices=[(role, UserRole(role).label) for role in sorted(SELF_REGISTRATION_ROLES)],
        default=UserRole.STUDENT,
    )
    password = serializers.CharField(write_only=True, min_length=8, style={"input_type": "password"})
    password_confirm = serializers.CharField(write_only=True, style={"input_type": "password"})

    def validate_email(self, value: str) -> str:
        normalized = User.objects.normalize_email(value).lower()
        if User.objects.filter(email=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate_password(self, value: str) -> str:
        validate_password(value)
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs["password"] != attrs["password_confirm"]:
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})
        return attrs


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """JWT login serializer returning access/refresh tokens and user details."""

    @classmethod
    def get_token(cls, user: User):
        token = super().get_token(user)
        token["role"] = user.role
        token["email"] = user.email
        return token

    def validate(self, attrs: dict) -> dict:
        data = super().validate(attrs)
        data["user"] = UserSerializer(self.user).data
        return data


class ProfileUpdateSerializer(serializers.ModelSerializer):
    """Input serializer for updating the authenticated user's profile."""

    class Meta:
        model = User
        fields = ("full_name", "phone_number")


class LogoutSerializer(serializers.Serializer):
    """Input serializer for blacklisting a refresh token on logout."""

    refresh = serializers.CharField(help_text="JWT refresh token to invalidate.")


class TokenPairSerializer(serializers.Serializer):
    """Schema helper representing JWT access and refresh tokens."""

    access = serializers.CharField()
    refresh = serializers.CharField()


class AuthResponseSerializer(serializers.Serializer):
    """Schema helper for registration response payload."""

    user = UserSerializer()
    tokens = TokenPairSerializer()


class LoginResponseSerializer(serializers.Serializer):
    """Schema helper for login response payload."""

    access = serializers.CharField()
    refresh = serializers.CharField()
    user = UserSerializer()


class MessageSerializer(serializers.Serializer):
    """Schema helper for simple status message responses."""

    detail = serializers.CharField()
