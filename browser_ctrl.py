"""Minimal Playwright browser controller (CDP attach or local Chrome)."""

from __future__ import annotations

import re
from typing import Optional

_pw = None
_browser = None
_page = None


def _get_page():
    global _pw, _browser, _page
    if _page and not _page.is_closed():
        return _page
    from playwright.sync_api import sync_playwright

    if _pw is None:
        _pw = sync_playwright().start()
    if _browser is None or not _browser.is_connected():
        try:
            _browser = _pw.chromium.connect_over_cdp("http://127.0.0.1:9222")
        except Exception:
            _browser = _pw.chromium.launch(channel="chrome", headless=False)
    ctx = _browser.contexts[0] if _browser.contexts else _browser.new_context()
    _page = ctx.pages[-1] if ctx.pages else ctx.new_page()
    return _page


def open_url(url: str) -> str:
    p = _get_page()
    p.goto(url if url.startswith("http") else f"https://{url}", wait_until="domcontentloaded", timeout=15000)
    return f"Opened {p.title() or url} in browser, sir."


def click_text(target: str) -> str:
    p = _get_page()
    pat = re.compile(re.escape(target), re.I)
    for loc in (p.get_by_role("button", name=pat), p.get_by_role("link", name=pat), p.get_by_text(pat)):
        if loc.count() > 0:
            loc.first.click(timeout=5000)
            return f"Clicked {target}, sir."
    return f"Could not find {target} on the page, sir."


def fill_field(field: str, value: str) -> str:
    p = _get_page()
    pat = re.compile(re.escape(field), re.I)
    for loc in (p.get_by_label(pat), p.get_by_placeholder(pat)):
        if loc.count() > 0:
            loc.first.fill(value, timeout=5000)
            return f"Filled {field}, sir."
    return f"Could not find field {field}, sir."


def read_page(max_chars: int = 3500) -> tuple[str, str, str]:
    p = _get_page()
    return p.title(), p.url, p.inner_text("body")[:max_chars]


def close():
    global _pw, _browser, _page
    for obj in (_browser, _pw):
        try:
            if obj:
                obj.stop() if obj is _pw else obj.close()
        except Exception:
            pass
    _pw = _browser = _page = None
