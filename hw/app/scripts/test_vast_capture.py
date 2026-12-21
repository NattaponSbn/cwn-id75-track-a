"""Privacy-regression tests for vast_capture.py. Run with pytest scripts/test_vast_capture.py."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys

import pytest


SCRIPT = Path(__file__).with_name("vast_capture.py")
SPEC = importlib.util.spec_from_file_location("vast_capture_under_test", SCRIPT)
assert SPEC and SPEC.loader
vc = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = vc
SPEC.loader.exec_module(vc)


@pytest.mark.parametrize("selector", vc.BLUR_SELECTORS)
def test_blur_selectors_are_valid_css(selector: str) -> None:
    """Keep selector syntax valid in Chromium via selftest, and nonempty here."""
    assert selector.strip()
    assert not any(c in selector for c in "\n\r")


@pytest.mark.parametrize(
    ("value", "kind"),
    [
        ("a.person+gpu@sub.example.co.th", "email"),
        ("Balance: $42.00", "balance"),
        ("Credits €1,234.56", "balance"),
        ("sk_" + "live_1234567890abcdefghijklmnop", "api_key"),
        ("Bearer abcdefghijklmnop1234", "api_key"),
        ("a1b2c3d4" * 4, "api_key"),
        ("A1" + "b" * 43, "api_key"),
        ("Credit balance:", "balance_label"),
    ],
)
def test_sensitive_text_patterns(value: str, kind: str) -> None:
    assert kind in vc.classify_text(value)


@pytest.mark.parametrize(
    "value",
    ["$0.452/hr", "$1.23", "GPU-8f2a1c3e-5b6d", "Billing", "2026-12-20T08:01:12Z"],
)
def test_regular_text_is_not_classified_as_sensitive(value: str) -> None:
    assert not vc.classify_text(value)


def test_storage_state_is_only_passed_as_a_path() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert 'kw["storage_state"] = str(storage_state)' in source
    for function, following in (("def check_storage_state", "def "), ("def open_context", "def ")):
        start = source.index(function)
        end = source.find(following, start + len(function))
        block = source[start:] if end < 0 else source[start:end]
        assert "json.load(" not in block and "json.loads(" not in block
        assert not re.search(r"\bcookies\b", block, re.I)


def test_help_is_available() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True, timeout=15
    )
    assert result.returncode == 0, result.stderr
    assert "--selftest" in result.stdout


def _playwright_chromium_available() -> tuple[bool, str]:
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except Exception as exc:  # pragma: no cover - depends on host setup
        return False, f"Playwright unavailable: {exc}"
    browser_root = Path(os.environ.get("PLAYWRIGHT_BROWSERS_PATH", Path.home() / ".cache/ms-playwright"))
    if browser_root == Path("0"):
        browser_root = Path.home() / ".cache/ms-playwright"
    candidates = list(browser_root.glob("chromium-*/chrome-linux/chrome"))
    candidates += list(browser_root.glob("chromium-*/chrome-linux64/chrome"))
    candidates += list(browser_root.glob("chromium-*/chrome-win/chrome.exe"))
    if not candidates:
        return False, f"Playwright Chromium not installed under {browser_root}"
    return True, ""


def test_selftest() -> None:
    available, reason = _playwright_chromium_available()
    if not available:
        pytest.skip(reason)
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--selftest"],
        capture_output=True,
        text=True,
        timeout=420,
        env=os.environ.copy(),
    )
    assert result.returncode == 0, result.stdout[-5000:] + result.stderr[-2000:]
    assert "SELFTEST PASS" in result.stdout
