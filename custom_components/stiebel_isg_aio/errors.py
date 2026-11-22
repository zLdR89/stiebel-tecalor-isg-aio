"""Übersetzte Exceptions (translations/*.json → "exceptions")."""

from __future__ import annotations

from typing import Any

from homeassistant.exceptions import HomeAssistantError

from .const import DOMAIN


def isg_error[E: HomeAssistantError](cls: type[E], key: str, **placeholders: Any) -> E:
    """Exception mit translation_key; str(err) liefert die englische Meldung."""
    return cls(
        translation_domain=DOMAIN,
        translation_key=key,
        translation_placeholders={k: str(v) for k, v in placeholders.items()},
    )
