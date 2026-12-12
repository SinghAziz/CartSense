"""Helpers for the optional shared-password dashboard gate."""

import hmac


def password_matches(candidate: str, expected: str | None) -> bool:
    return bool(expected) and hmac.compare_digest(candidate, expected)
