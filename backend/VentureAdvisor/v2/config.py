"""Configuration, versioning constants, and feature flags for Venture Advisor V2."""

from __future__ import annotations

import os

V2_SCHEMA_VERSION = 2
V2_ENGINE_VERSION = "2.0.0"
V2_RULES_VERSION = "2.0.0"
V2_INTAKE_PROMPT_VERSION = "v2.0.0"
V2_MEMO_PROMPT_VERSION = "v2.0.0"


def is_venture_v2_enabled() -> bool:
    """Return whether Venture Advisor V2 is enabled via VENTURE_ADVISOR_V2_ENABLED."""
    raw = os.getenv("VENTURE_ADVISOR_V2_ENABLED", "true").strip().lower()
    return raw not in {"0", "false", "off", "no", "disabled"}


def get_venture_default_version() -> str:
    """Return the default advisor version for clients ('v2' when enabled, else 'v1')."""
    if not is_venture_v2_enabled():
        return "v1"
    raw = os.getenv("VENTURE_ADVISOR_DEFAULT_VERSION", "v2").strip().lower()
    return "v1" if raw == "v1" else "v2"
