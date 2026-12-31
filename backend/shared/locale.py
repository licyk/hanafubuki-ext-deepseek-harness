"""Messages shared by provider validation and native management views."""

import json
import locale as system_locale
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parents[2]


def _language(value: str | None) -> str | None:
    """Normalize BCP 47, POSIX and Windows language names used by Python."""
    token = re.split(r"[-_.@\s(]", (value or "").strip().casefold(), maxsplit=1)[0]
    if token in {"zh", "chinese"}:
        return "zh"
    if token in {"en", "english"}:
        return "en"
    return None


def _effective_language(preference: str | None) -> str:
    explicit = _language(preference)
    if explicit:
        return explicit
    if (preference or "auto").strip().casefold() not in {"auto", ""}:
        return "en"
    environment = next((os.environ[key] for key in ("LC_ALL", "LC_MESSAGES", "LANG") if os.environ.get(key)), "")
    language = _language(environment)
    if language:
        return language
    # C and C.UTF-8 are commonly inherited by the host's bundled Python
    # on Windows, where they do not represent the user's display language.
    neutral = re.split(r"[.@]", environment.strip().casefold(), maxsplit=1)[0]
    if neutral not in {"", "c", "posix"}:
        return "en"
    try:
        return _language(system_locale.getlocale()[0]) or "en"
    except (ValueError, TypeError, OSError):
        return "en"


@lru_cache(maxsize=2)
def _load_strings(language: str) -> dict[str, Any]:
    try:
        return json.loads((PACKAGE_ROOT / "locales" / f"{language}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def locale_strings(locale: str | None) -> dict[str, Any]:
    """Use explicit host language first; auto follows locale environment and OS."""
    return _load_strings(_effective_language(locale))
