"""Audit trail. The app role can add and read rows, never change or delete them."""

import re
import uuid
from collections.abc import Iterator, Mapping
from typing import Any

from sqlalchemy.orm import Session

from rfp.db.platform_models import AuditLog

# Found anywhere in a key: "password_hash", "accessToken" and "clientsecret" are all refused.
_FORBIDDEN_PARTS = ("password", "passwd", "passphrase", "token", "secret", "gstin", "apikey")
# Refused only as a whole word, because "company" contains "pan".
_FORBIDDEN_WORDS = {"pan", "pwd", "otp"}
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+")


def _is_forbidden(key: str) -> bool:
    words = [word.lower() for word in _WORD.findall(key)]
    joined = "".join(words)
    return not _FORBIDDEN_WORDS.isdisjoint(words) or any(
        part in joined for part in _FORBIDDEN_PARTS
    )


def _keys(value: Any) -> Iterator[str]:
    if isinstance(value, Mapping):
        for key, item in value.items():
            yield str(key)
            yield from _keys(item)
    elif isinstance(value, list | tuple):
        for item in value:
            yield from _keys(item)


def record(
    session: Session,
    action: str,
    *,
    tenant_id: uuid.UUID | None,
    user_id: uuid.UUID | None,
    object_type: str | None = None,
    object_id: str | None = None,
    details: Mapping[str, Any] | None = None,
) -> AuditLog:
    """Add one audit row to the caller's transaction, so it is saved only if the change is.

    tenant_id and user_id have no default: pass None only for a platform action or an unknown
    user. Raises ValueError if a detail key, at any depth, names a secret or a tax number.
    """
    forbidden = sorted({key for key in _keys(details) if _is_forbidden(key)})
    if forbidden:
        raise ValueError(f"Audit details must not contain: {', '.join(forbidden)}")
    row = AuditLog(
        tenant_id=tenant_id,
        user_id=user_id,
        action=action,
        object_type=object_type,
        object_id=object_id,
        details=None if details is None else dict(details),
    )
    session.add(row)
    return row
