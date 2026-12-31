"""Regression coverage for backend locale resolution in auto mode."""

import os
from unittest.mock import patch

import pytest

from shared.locale import locale_strings
from tests.support import ROOT


@pytest.mark.parametrize(
    ("preference", "environment", "system", "expected"),
    [
        ("auto", {"LANG": "C.UTF-8"}, "Chinese (Simplified)_China", "zh"),
        ("auto", {"LANG": "C"}, "zh_CN", "zh"),
        ("auto", {"LANG": "POSIX"}, "zh-CN", "zh"),
        ("auto", {}, "Chinese (Traditional)_Taiwan", "zh"),
        ("auto", {"LANG": "en_US.UTF-8"}, "Chinese (Simplified)_China", "en"),
        ("auto", {"LANG": "zh_CN.UTF-8"}, "en_US", "zh"),
        ("auto", {"LANG": "C.UTF-8", "LC_MESSAGES": "zh_CN.UTF-8"}, "en_US", "zh"),
        ("zh-CN", {"LANG": "en_US.UTF-8"}, "en_US", "zh"),
        ("zh_CN", {}, "en_US", "zh"),
        ("zh", {}, "en_US", "zh"),
        ("en-US", {"LANG": "zh_CN.UTF-8"}, "zh_CN", "en"),
        ("en", {}, "Chinese (Simplified)_China", "en"),
        ("fr-FR", {}, "zh_CN", "en"),
        ("auto", {"LANG": "fr_FR.UTF-8"}, "zh_CN", "en"),
        ("auto", {}, "unknown", "en"),
        ("auto", {}, None, "en"),
    ],
)
def test_locale_resolution(preference, environment, system, expected):
    import json

    with (
        patch.dict(os.environ, environment, clear=True),
        patch("shared.locale.system_locale.getlocale", return_value=(system, "936")),
    ):
        strings = locale_strings(preference)
    assert strings == json.loads((ROOT / "locales" / f"{expected}.json").read_text(encoding="utf-8"))


def test_locale_unavailable_is_english():
    with (
        patch.dict(os.environ, {"LANG": "C.UTF-8"}, clear=True),
        patch("shared.locale.system_locale.getlocale", side_effect=ValueError),
    ):
        assert locale_strings("auto") == locale_strings("en")
