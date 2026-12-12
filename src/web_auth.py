"""Helpers for the shared-password dashboard gate."""

import hmac
from collections.abc import Mapping


def password_matches(candidate: str, expected: str | None) -> bool:
    return bool(expected) and hmac.compare_digest(candidate, expected)


def auth_required(environ: Mapping[str, str]) -> bool:
    return environ.get("CARTSENSE_ENABLE_AUTH", "").lower() in {"1", "true", "yes"}
