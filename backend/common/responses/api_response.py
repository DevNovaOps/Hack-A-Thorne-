"""Standardized JSON API response helpers."""

from rest_framework import status
from rest_framework.response import Response


def success_response(data=None, message='Success', status_code=status.HTTP_200_OK):
    """Return a consistent success envelope."""
    payload = {
        'success': True,
        'message': message,
        'data': data if data is not None else {},
    }
    return Response(payload, status=status_code)


def error_response(message='An error occurred', errors=None, status_code=status.HTTP_400_BAD_REQUEST):
    """Return a consistent error envelope."""
    payload = {
        'success': False,
        'message': message,
        'errors': errors if errors is not None else {},
    }
    return Response(payload, status=status_code)
