"""Tiny resilient HTTP helpers for the real-fetch agents.

Both helpers return None on any failure so an agent can gracefully fall back to
a cached snapshot / canned record — the live fetch is best-effort, the demo
never breaks.
"""

from __future__ import annotations

from typing import Any, Optional

import httpx

# A browser-like UA improves the odds of getting past basic bot filtering.
BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0 Safari/537.36"
)


def get_text(url: str, timeout: float = 8.0) -> Optional[str]:
    try:
        resp = httpx.get(
            url,
            headers={"User-Agent": BROWSER_UA, "Accept": "text/html"},
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code == 200 and len(resp.text) > 500:
            return resp.text
    except Exception:
        pass
    return None


def get_json(
    url: str, params: Optional[dict[str, Any]] = None, timeout: float = 8.0
) -> Optional[dict[str, Any]]:
    try:
        resp = httpx.get(
            url,
            params=params,
            headers={"User-Agent": BROWSER_UA, "Accept": "application/json"},
            timeout=timeout,
            follow_redirects=True,
        )
        if resp.status_code == 200:
            return resp.json()
    except Exception:
        pass
    return None
