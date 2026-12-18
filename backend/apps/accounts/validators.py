"""Custom Django password complexity validator."""

import re

from django.core.exceptions import ValidationError


class PasswordComplexityValidator:
    """Require uppercase, lowercase, digit, and special character in passwords."""

    def validate(self, password, user=None):
        missing = []
        if not re.search(r'[A-Z]', password):
            missing.append('an uppercase letter')
        if not re.search(r'[a-z]', password):
            missing.append('a lowercase letter')
        if not re.search(r'[0-9]', password):
            missing.append('a number')
        if not re.search(r'[^A-Za-z0-9]', password):
            missing.append('a special character')

        if missing:
            raise ValidationError(
                f"Password must contain {', '.join(missing)}.",
                code='password_complexity',
            )

    def get_help_text(self):
        return (
            'Your password must be at least 8 characters and include an uppercase letter, '
            'a lowercase letter, a number, and a special character.'
        )
