"""Centralized DRF exception handler producing standardized JSON error payloads."""

import logging

from rest_framework import status
from rest_framework.exceptions import (
    AuthenticationFailed,
    NotAuthenticated,
    PermissionDenied,
    Throttled,
    ValidationError,
)
from rest_framework.views import exception_handler

from common.responses import error_response

logger = logging.getLogger(__name__)


def _extract_first_error_message(detail):
    """Extract a readable summary message from DRF error structures."""
    if isinstance(detail, dict):
        if 'detail' in detail:
            return str(detail['detail'])
        for key, val in detail.items():
            first = _extract_first_error_message(val)
            if first:
                return f'{key}: {first}' if key != 'non_field_errors' else first
    elif isinstance(detail, list) and detail:
        return _extract_first_error_message(detail[0])
    elif detail is not None:
        return str(detail)
    return 'Request could not be processed.'


def custom_exception_handler(exc, context):
    """Normalize all DRF and JWT exceptions into the standard error format."""
    response = exception_handler(exc, context)

    if response is None:
        logger.exception('Unhandled server exception in API view: %s', exc)
        return error_response(
            message='Internal server error.',
            errors={},
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

    raw_data = response.data
    errors = raw_data if isinstance(raw_data, dict) else {'detail': raw_data}

    if isinstance(exc, ValidationError):
        message = _extract_first_error_message(raw_data)
    elif isinstance(exc, (AuthenticationFailed, NotAuthenticated)):
        message = str(raw_data.get('detail', 'Authentication credentials were not provided or are invalid.')) if isinstance(raw_data, dict) else 'Authentication failed.'
    elif isinstance(exc, PermissionDenied):
        message = str(raw_data.get('detail', 'You do not have permission to perform this action.')) if isinstance(raw_data, dict) else 'Permission denied.'
    elif isinstance(exc, Throttled):
        message = 'Too many requests. Please wait a moment and try again.'
    else:
        message = _extract_first_error_message(raw_data)

    return error_response(
        message=message,
        errors=errors,
        status_code=response.status_code,
    )
