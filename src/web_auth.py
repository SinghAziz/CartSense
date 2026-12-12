"""Helpers for the shared-password dashboard gate."""

import hmac
from collections.abc import Mapping


def password_matches(candidate: str, expected: str | None) -> bool:
    return bool(expected) and hmac.compare_digest(candidate, expected)


def auth_required(environ: Mapping[str, str]) -> bool:
    deployed_on_render = environ.get("RENDER", "").lower() == "true"
    explicitly_required = environ.get("CARTSENSE_REQUIRE_AUTH", "").lower() in {
        "1",
        "true",
        "yes",
    }
    return deployed_on_render or explicitly_required
