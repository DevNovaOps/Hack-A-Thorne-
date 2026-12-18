"""Audit logging service with defensive secret redaction."""

import logging

from common.utilities import get_client_ip, get_user_agent

from .models import AuditLog

logger = logging.getLogger(__name__)

SENSITIVE_KEY_FRAGMENTS = (
    'password',
    'token',
    'access',
    'refresh',
    'secret',
    'authorization',
    'cookie',
    'otp',
)


def _sanitize_metadata(value):
    """Strip sensitive keys recursively before persisting audit metadata."""
    if isinstance(value, dict):
        cleaned = {}
        for key, val in value.items():
            key_lower = str(key).lower()
            if any(fragment in key_lower for fragment in SENSITIVE_KEY_FRAGMENTS):
                cleaned[key] = '[REDACTED]'
            else:
                cleaned[key] = _sanitize_metadata(val)
        return cleaned
    if isinstance(value, list):
        return [_sanitize_metadata(item) for item in value]
    return value


def record_audit_event(
    event_type: str,
    *,
    user=None,
    request=None,
    entity_type: str = 'auth',
    entity_id: str = '',
    metadata: dict | None = None,
):
    """Create a sanitized AuditLog row and emit a structured log entry."""
    safe_metadata = _sanitize_metadata(metadata or {})
    actor = user if (user is not None and getattr(user, 'is_authenticated', True)) else None

    entry = AuditLog.objects.create(
        user=actor,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=str(entity_id or (actor.id if actor else '')),
        ip_address=get_client_ip(request),
        user_agent=get_user_agent(request),
        metadata=safe_metadata,
    )
    logger.info(
        'audit_event=%s entity_type=%s entity_id=%s actor=%s',
        event_type,
        entity_type,
        entry.entity_id,
        actor.email if actor else 'anonymous',
    )
    return entry
