"""Gap-free document numbers (vouchers, receipts, certificates).

`allocate` must run inside the same transaction that saves the document: the sequence row is
locked FOR UPDATE, so two users saving at once get consecutive numbers, and a rollback gives
the number back.
"""

import re

from django.db import IntegrityError, transaction

from core.errors import ValidationFailed
from core.models import NumberSequence

TOKEN_RE = re.compile(r"\{([A-Z]+)(?::(\d))?\}")
ALLOWED_TOKENS = {"SC", "FY", "TYPE", "SEQ"}


def validate_pattern(pattern: str) -> None:
    tokens = TOKEN_RE.findall(pattern)
    names = [name for name, _ in tokens]
    unknown = set(names) - ALLOWED_TOKENS
    if unknown:
        raise ValidationFailed(
            fields={"pattern": [f"Unknown token(s): {', '.join(sorted(unknown))}."]}
        )
    if names.count("SEQ") != 1:
        raise ValidationFailed(fields={"pattern": ["The pattern must contain {SEQ} exactly once."]})
    if len(pattern) > 60:
        raise ValidationFailed(fields={"pattern": ["The pattern is too long."]})


def format_number(pattern: str, seq: int, **tokens: str) -> str:
    def repl(match: re.Match[str]) -> str:
        name, width = match.group(1), match.group(2)
        if name == "SEQ":
            return str(seq).zfill(int(width or 1))
        return str(tokens.get(name, ""))

    return TOKEN_RE.sub(repl, pattern)


def allocate(seq_type: str, scope_key: str) -> int:
    """Return the next number for (seq_type, scope_key). Must be called inside atomic()."""
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("numbering.allocate() must run inside transaction.atomic().")
    qs = NumberSequence.objects.select_for_update()
    row = qs.filter(seq_type=seq_type, scope_key=scope_key).first()
    if row is None:
        try:
            with transaction.atomic():
                NumberSequence.objects.create(seq_type=seq_type, scope_key=scope_key, next_value=1)
        except IntegrityError:
            pass  # another request created it first; fall through and lock it
        row = qs.get(seq_type=seq_type, scope_key=scope_key)
    value = row.next_value
    row.next_value = value + 1
    row.save(update_fields=["next_value"])
    return value
