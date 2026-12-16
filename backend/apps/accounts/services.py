"""Business logic services for authentication and account management."""

from django.db import transaction
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import User, UserRole

SELF_REGISTRATION_ROLES = frozenset(
    {
        UserRole.INSTITUTE,
        UserRole.EMPLOYER,
        UserRole.TRAINER,
        UserRole.STUDENT,
    }
)


def get_tokens_for_user(user: User) -> dict[str, str]:
    """Generate a JWT access and refresh token pair for the given user."""
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["email"] = user.email
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


@transaction.atomic
def register_user(
    *,
    email: str,
    password: str,
    full_name: str,
    role: str = UserRole.STUDENT,
    phone_number: str = "",
) -> tuple[User, dict[str, str]]:
    """Register a new non-privileged platform user and issue JWT tokens."""
    if role not in SELF_REGISTRATION_ROLES:
        allowed = ", ".join(sorted(SELF_REGISTRATION_ROLES))
        raise ValidationError(
            {"role": f"Self-registration is only permitted for roles: {allowed}."}
        )

    normalized_email = User.objects.normalize_email(email).lower()
    if User.objects.filter(email=normalized_email).exists():
        raise ValidationError({"email": "A user with this email already exists."})

    user = User.objects.create_user(
        email=normalized_email,
        password=password,
        full_name=full_name,
        role=role,
        phone_number=phone_number,
    )
    tokens = get_tokens_for_user(user)
    return user, tokens


def update_user_profile(user: User, *, validated_data: dict) -> User:
    """Update allowed profile fields for an authenticated user."""
    allowed_fields = ("full_name", "phone_number")
    updated_fields: list[str] = []

    for field in allowed_fields:
        if field in validated_data:
            setattr(user, field, validated_data[field])
            updated_fields.append(field)

    if updated_fields:
        updated_fields.append("updated_at")
        user.save(update_fields=updated_fields)

    return user


def logout_user(*, refresh_token: str) -> None:
    """Blacklist the supplied refresh token to invalidate the session."""
    try:
        token = RefreshToken(refresh_token)
        token.blacklist()
    except TokenError as exc:
        raise ValidationError({"refresh": "Invalid or expired refresh token."}) from exc
