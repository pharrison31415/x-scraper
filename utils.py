from __future__ import annotations
from typing import List, Optional
import re
from datetime import datetime
from playwright.sync_api import Locator

def int_to_human(n: int | None) -> str:
    if n is None:
        return "—"
    if n >= 1_000_000_000:
        v = n / 1_000_000_000
        return f"{v:.1f}".rstrip("0").rstrip(".") + "B"
    if n >= 1_000_000:
        v = n / 1_000_000
        return f"{v:.1f}".rstrip("0").rstrip(".") + "M"
    if n >= 1_000:
        v = n / 1_000
        return f"{v:.1f}".rstrip("0").rstrip(".") + "K"
    return str(n)

def fmt_time(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        # Playwright's <time datetime="...Z"> -> handle the Zulu suffix
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        # show local time with tz abbreviation
        return dt.astimezone().strftime("%Y-%m-%d %H:%M %Z")
    except Exception:
        return iso



_NUM_RE = re.compile(r"^\s*([0-9]{1,3}(?:,[0-9]{3})*|[0-9]+(?:\.[0-9]+)?)([KMB]?)\s*$", re.I)

def human_to_int(s: str) -> Optional[int]:
    """
    Convert '5.3K', '1M', '10K', '152K', '1,234' to int.
    Returns None if parsing fails.
    """
    if not s:
        return None
    s = s.strip()
    m = _NUM_RE.match(s)
    if not m:
        return None
    num = float(m.group(1).replace(",", ""))
    suffix = m.group(2).upper()
    mult = 1
    if suffix == "K":
        mult = 1_000
    elif suffix == "M":
        mult = 1_000_000
    elif suffix == "B":
        mult = 1_000_000_000
    return int(round(num * mult))


def first_text(locator: Locator) -> Optional[str]:
    try:
        txt = locator.first.inner_text(timeout=1000)
        return txt.strip() if txt else None
    except Exception:
        return None


def text_contents(locator: Locator) -> List[str]:
    try:
        return [t.strip() for t in locator.all_text_contents() if t and t.strip()]
    except Exception:
        return []


def attr(locator: Locator, name: str) -> Optional[str]:
    try:
        val = locator.first.get_attribute(name, timeout=1000)
        return val if val is not None else None
    except Exception:
        return None


def get_handle_from_status_url(href: str) -> Optional[str]:
    # '/username/status/12345' -> '@username'
    if not href or "/status/" not in href:
        return None
    parts = href.split("/")
    # ['', 'username', 'status', 'id']
    if len(parts) >= 3 and parts[1]:
        return "@" + parts[1]
    return None