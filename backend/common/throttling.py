"""Custom DRF rate throttle classes."""

from rest_framework.throttling import AnonRateThrottle


class AuthRateThrottle(AnonRateThrottle):
    """Rate limit sensitive authentication endpoints."""

    scope = 'auth'
