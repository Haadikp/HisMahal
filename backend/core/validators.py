from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _


class MaximumLengthPasswordValidator:
    """Rejects very long passwords so hashing cannot be used for denial of service."""

    def __init__(self, max_length: int = 128) -> None:
        self.max_length = max_length

    def validate(self, password: str, user=None) -> None:
        if len(password) > self.max_length:
            raise ValidationError(
                _("Password must be at most %(max)d characters.") % {"max": self.max_length},
                code="password_too_long",
            )

    def get_help_text(self) -> str:
        return _("Your password must be at most %(max)d characters.") % {"max": self.max_length}
