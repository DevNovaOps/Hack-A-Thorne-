"""Authentication, profile, and password management API views."""

import logging

from django.conf import settings
from django.contrib.auth import authenticate, get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken

from apps.audit.models import AuditEventType
from apps.audit.services import record_audit_event
from common.responses import error_response, success_response
from common.throttling import AuthRateThrottle

from .serializers import (
    ChangePasswordSerializer,
    ForgotPasswordSerializer,
    LoginSerializer,
    LogoutSerializer,
    ProfileUpdateSerializer,
    RegisterSerializer,
    ResetPasswordSerializer,
    UserSerializer,
)

User = get_user_model()
logger = logging.getLogger(__name__)


def _issue_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {
        'access': str(refresh.access_token),
        'refresh': str(refresh),
        'user': UserSerializer(user).data,
    }


class RegisterView(APIView):
    """Register a new VeriShield AI user and issue JWT tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        record_audit_event(
            AuditEventType.USER_REGISTERED,
            user=user,
            request=request,
            metadata={'email': user.email},
        )

        return success_response(
            data=_issue_tokens_for_user(user),
            message='Registration successful',
            status_code=status.HTTP_201_CREATED,
        )


class LoginView(APIView):
    """Authenticate with email + password and issue JWT access and refresh tokens."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email']
        password = serializer.validated_data['password']
        user = authenticate(request=request, email=email, password=password)

        if user is None or not user.is_active:
            record_audit_event(
                AuditEventType.LOGIN_FAILED,
                request=request,
                metadata={'email': email},
            )
            return error_response(
                message='Invalid credentials',
                errors={},
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        record_audit_event(
            AuditEventType.LOGIN_SUCCESS,
            user=user,
            request=request,
            metadata={'email': user.email},
        )

        return success_response(
            data=_issue_tokens_for_user(user),
            message='Login successful',
            status_code=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    """Blacklist the provided refresh token to terminate the session."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()

        record_audit_event(
            AuditEventType.LOGOUT,
            user=request.user,
            request=request,
        )

        return success_response(
            data={},
            message='Logout successful',
            status_code=status.HTTP_200_OK,
        )


class TokenRefreshAPIView(APIView):
    """Generate a fresh access token (and rotated refresh token) from a valid refresh token."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = TokenRefreshSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except (TokenError, InvalidToken) as exc:
            return error_response(
                message='Refresh token is invalid or expired.',
                errors={'refresh': str(exc)},
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        return success_response(
            data=serializer.validated_data,
            message='Token refreshed successfully',
            status_code=status.HTTP_200_OK,
        )


class MeView(APIView):
    """Retrieve or update the authenticated user's profile."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return success_response(
            data={'user': UserSerializer(request.user).data},
            message='Profile retrieved successfully',
        )

    def patch(self, request):
        serializer = ProfileUpdateSerializer(
            instance=request.user,
            data=request.data,
            partial=True,
        )
        serializer.is_valid(raise_exception=True)
        changed_fields = list(serializer.validated_data.keys())
        user = serializer.save()

        record_audit_event(
            AuditEventType.PROFILE_UPDATED,
            user=user,
            request=request,
            metadata={'updated_fields': changed_fields},
        )

        return success_response(
            data={'user': UserSerializer(user).data},
            message='Profile updated successfully',
        )


class ChangePasswordView(APIView):
    """Change the authenticated user's password."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save()

        record_audit_event(
            AuditEventType.PASSWORD_CHANGED,
            user=request.user,
            request=request,
        )

        return success_response(
            data={},
            message='Password changed successfully',
        )


class ForgotPasswordView(APIView):
    """Initiate a time-limited password reset without leaking account existence."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']

        user = User.objects.filter(email__iexact=email, is_active=True).first()
        response_data = {}
        if user is not None:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            request_origin = request.headers.get('Origin')
            if request_origin and request_origin in settings.CORS_ALLOWED_ORIGINS:
                frontend_origin = request_origin
            elif settings.CORS_ALLOWED_ORIGINS:
                frontend_origin = settings.CORS_ALLOWED_ORIGINS[0]
            else:
                frontend_origin = 'http://localhost:5173'
            reset_url = f'{frontend_origin}/reset-password?uid={uid}&token={token}'

            expiry_minutes = max(1, int(getattr(settings, 'PASSWORD_RESET_TIMEOUT', 1800)) // 60)
            email_context = {
                'full_name': user.full_name,
                'email': user.email,
                'checkpoint': user.checkpoint or 'Terminal 3 — International Arrivals',
                'reset_url': reset_url,
                'expiry_minutes': expiry_minutes,
            }
            text_body = render_to_string('accounts/emails/password_reset.txt', email_context)
            html_body = render_to_string('accounts/emails/password_reset.html', email_context)
            sender_addr = getattr(settings, 'DEFAULT_FROM_EMAIL', 'no-reply@verishield.local')
            from_header = (
                sender_addr
                if '<' in sender_addr
                else f'VeriShield AI Security <{sender_addr}>'
            )

            try:
                msg = EmailMultiAlternatives(
                    subject='VeriShield AI — Reset Your Officer Password',
                    body=text_body,
                    from_email=from_header,
                    to=[user.email],
                )
                msg.attach_alternative(html_body, 'text/html')
                msg.send(fail_silently=False)
            except Exception as exc:
                logger.exception('Failed to send password reset email to %s: %s', user.email, exc)

            record_audit_event(
                AuditEventType.PASSWORD_RESET_REQUESTED,
                user=user,
                request=request,
                metadata={'email': user.email},
            )

            # In local dev without SMTP configured, return the reset URL so it can be tested in-browser.
            if (
                settings.DEBUG
                and getattr(settings, 'EMAIL_BACKEND', '') == 'django.core.mail.backends.console.EmailBackend'
            ):
                response_data['reset_url'] = reset_url

        return success_response(
            data=response_data,
            message='If an account exists with this email, password reset instructions have been sent.',
        )


class ResetPasswordView(APIView):
    """Complete password reset using a valid uid and time-limited token."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [AuthRateThrottle]

    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        record_audit_event(
            AuditEventType.PASSWORD_RESET_COMPLETED,
            user=user,
            request=request,
        )

        return success_response(
            data={},
            message='Password reset successful. You may now sign in with your new password.',
        )
