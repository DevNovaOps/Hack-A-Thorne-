"""Safe HTTP request metadata extraction utilities."""


def get_client_ip(request):
    """Extract client IP address from request headers safely."""
    if request is None:
        return None
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        return x_forwarded_for.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def get_user_agent(request):
    """Return a bounded User-Agent string for audit records."""
    if request is None:
        return ''
    return (request.META.get('HTTP_USER_AGENT') or '')[:255]
