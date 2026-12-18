"""Development Django settings for VeriShield AI backend."""

from .base import *  # noqa: F401, F403

DEBUG = True

EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'
DEFAULT_FROM_EMAIL = 'no-reply@verishield.local'
