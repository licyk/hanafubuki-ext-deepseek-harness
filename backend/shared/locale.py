"""Messages shared by provider validation and management frames."""

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parents[2]
# A frame has the application's ``common`` messages only (docs/extension-
# protocol.md, Frames: `UiStringKey`), so this page words its own labels. The
# one it does not send is ``loading``: `LoadingState` and `LoadMoreSentinel`
# are the components' and say it themselves.
HOST_STRINGS = frozenset({"loading"})


@lru_cache(maxsize=4)
def locale_strings(locale: str) -> dict[str, Any]:
    """The package's strings for ``locale`` (``auto`` follows ``LANG``), English when it has none."""
    if locale not in ("en", "zh"):
        locale = "zh" if os.environ.get("LANG", "").lower().startswith("zh") else "en"
    try:
        return json.loads((PACKAGE_ROOT / "locales" / f"{locale}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def page_strings(locale: str) -> dict[str, str]:
    """What the page draws: its ``frame`` strings, without the ones the host's own components say.

    A label the application already words — Installed, Switch, Latest, the
    refresh button — comes from the host through the component bundle, so
    sending it again would let the two disagree.
    """
    frame = locale_strings(locale).get("frame", {})
    return {name: text for name, text in frame.items() if name not in HOST_STRINGS}
