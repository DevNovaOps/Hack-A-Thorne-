"""Custom DRF rate throttle classes."""

from rest_framework.throttling import AnonRateThrottle, UserRateThrottle


class AuthRateThrottle(AnonRateThrottle):
    """Rate limit sensitive authentication endpoints."""

    scope = 'auth'


class UploadRateThrottle(UserRateThrottle):
    """Rate limit authenticated document upload endpoints."""

    scope = 'upload'
