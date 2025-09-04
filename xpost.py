from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import List, Optional, Dict
from urllib.parse import urljoin
import re

from datetime import datetime, timezone
from playwright.sync_api import Locator

def _int_to_human(n: int | None) -> str:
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

def _fmt_time(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        # Playwright's <time datetime="...Z"> -> handle the Zulu suffix
        dt = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        # show local time with tz abbreviation
        return dt.astimezone().strftime("%Y-%m-%d %H:%M %Z")
    except Exception:
        return iso

# Optional: pretty printer for Counts
def counts_to_string(c: Counts) -> str:
    parts = []
    if c.replies is not None:
        parts.append(f"💬 {_int_to_human(c.replies)}")
    if c.reposts is not None:
        parts.append(f"🔁 {_int_to_human(c.reposts)}")
    if c.likes is not None:
        parts.append(f"❤️ {_int_to_human(c.likes)}")
    if c.bookmarks is not None:
        parts.append(f"🔖 {_int_to_human(c.bookmarks)}")
    if c.views is not None:
        parts.append(f"👁 {_int_to_human(c.views)}")
    return " | ".join(parts) if parts else "—"

# Attach a __str__ to the dataclasses

def counts__str__(self: Counts) -> str:
    return counts_to_string(self)

# ---------------- Models ---------------- #

@dataclass
class Media:
    url: str
    alt: Optional[str] = None
    type: str = "photo"  # 'photo' | 'gif' | 'video' (we default to photo here)

@dataclass
class Counts:
    replies: Optional[int] = None
    reposts: Optional[int] = None
    likes: Optional[int] = None
    bookmarks: Optional[int] = None
    views: Optional[int] = None

@dataclass
class XPost:
    post_id: Optional[str] = None
    url: Optional[str] = None
    created_at_iso: Optional[str] = None

    author_display_name: Optional[str] = None
    author_handle: Optional[str] = None  # @user
    author_url: Optional[str] = None
    verified: bool = False
    badges: List[str] = field(default_factory=list)

    text: str = ""
    avatar_url: Optional[str] = None
    media: List[Media] = field(default_factory=list)

    counts: Counts = field(default_factory=Counts)

    def __str__(self):
        name = self.author_display_name or ""
        handle = self.author_handle or ""
        check = " ✓" if self.verified else ""
        who = f"{name} ({handle}){check}".strip() if name or handle else ("Verified" if self.verified else "")

        when = _fmt_time(self.created_at_iso)
        url = self.url or ""
        meta_line = " · ".join([p for p in (when, url) if p])

        # post body (collapse whitespace)
        body = (self.text or "").strip()

        # media summary (show up to 3 URLs)
        media_line = ""
        if self.media:
            shown = [m.url for m in self.media[:3] if m.url]
            extra = len(self.media) - len(shown)
            if shown:
                media_line = "Media: " + ", ".join(shown) + (f" (+{extra} more)" if extra > 0 else "")

        counts_line = str(self.counts) if self.counts else ""

        lines = [l for l in (who, meta_line, body, media_line, counts_line) if l]
        return "\n".join(lines) if lines else f"XPost(id={self.post_id or '—'})"



# ---------------- Helpers ---------------- #

_NUM_RE = re.compile(r"^\s*([0-9]{1,3}(?:,[0-9]{3})*|[0-9]+(?:\.[0-9]+)?)([KMB]?)\s*$", re.I)

def _human_to_int(s: str) -> Optional[int]:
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


def _first_text(locator) -> Optional[str]:
    try:
        txt = locator.first.inner_text()
        return txt.strip() if txt else None
    except Exception:
        return None


def _text_contents(locator) -> List[str]:
    try:
        return [t.strip() for t in locator.all_text_contents() if t and t.strip()]
    except Exception:
        return []


def _attr(locator, name: str) -> Optional[str]:
    try:
        val = locator.first.get_attribute(name)
        return val if val is not None else None
    except Exception:
        return None


def _get_handle_from_status_url(href: str) -> Optional[str]:
    # '/username/status/12345' -> '@username'
    if not href or "/status/" not in href:
        return None
    parts = href.split("/")
    # ['', 'username', 'status', 'id']
    if len(parts) >= 3 and parts[1]:
        return "@" + parts[1]
    return None


def _parse_counts_from_aria(label: str) -> Counts:
    """
    Example aria-label:
      "5363 replies, 1068 reposts, 10665 likes, 79 bookmarks, 152360 views"
    """
    counts = Counts()
    if not label:
        return counts
    pieces = [p.strip() for p in label.split(",")]
    for p in pieces:
        lower = p.lower()
        m = re.search(r"([0-9][0-9,.\w]*)", lower)
        num = _human_to_int(m.group(1)) if m else None
        if "repl" in lower:
            counts.replies = num
        elif "repost" in lower or "retweet" in lower:
            counts.reposts = num
        elif "like" in lower:
            counts.likes = num
        elif "bookmark" in lower:
            counts.bookmarks = num
        elif "view" in lower:
            counts.views = num
    return counts


def _merge_counts(primary: Counts, fallback: Counts) -> Counts:
    return Counts(
        replies=primary.replies if primary.replies is not None else fallback.replies,
        reposts=primary.reposts if primary.reposts is not None else fallback.reposts,
        likes=primary.likes if primary.likes is not None else fallback.likes,
        bookmarks=primary.bookmarks if primary.bookmarks is not None else fallback.bookmarks,
        views=primary.views if primary.views is not None else fallback.views,
    )


# ---------------- Main extractor ---------------- #

def parse_xpost_from_article(loc: Locator, base_url: str = "https://x.com") -> XPost:
    """
    Extracts a single post from an <article> ElementHandle (Playwright).
    """
    post = XPost()

    # 1) Core URLs / IDs / time
    time_el = loc.locator("time").first
    post.created_at_iso = _attr(time_el, "datetime")

    # Find the canonical status link (usually adjacent to <time>)
    status_a = loc.locator('a[href*="/status/"]').first
    status_href = _attr(status_a, "href")
    if status_href:
        post.url = urljoin(base_url, status_href)
        # Extract id: .../status/123?...
        m = re.search(r"/status/(\d+)", status_href)
        if m:
            post.post_id = m.group(1)
        # Handle from status URL is very reliable
        post.author_handle = _get_handle_from_status_url(status_href)

    # 2) Author bits
    # Display name: prefer the <div dir="ltr"> under [data-testid="User-Name"] that doesn't start with '@'
    user_block = loc.locator('[data-testid="User-Name"]').first
    # grab all visible text lines
    name_candidates = _text_contents(user_block)
    if name_candidates:
        # Pick the first that doesn't start with '@' and isn't just punctuation
        post.author_display_name = next((t for t in name_candidates if not t.startswith("@") and t not in ("·",)), None)

    # Author URL (profile)
    profile_a = user_block.locator('a[href^="/"]:not([href*="/status/"])').first
    profile_href = _attr(profile_a, "href")
    if profile_href:
        post.author_url = urljoin(base_url, profile_href)
        # If handle still missing, derive from profile href
        if not post.author_handle and profile_href.count("/") == 1:
            post.author_handle = "@" + profile_href.strip("/")

    # Verified badge
    # Either <svg data-testid="icon-verified"> or svg[aria-label="Verified account"]
    post.verified = (
        loc.locator('[data-testid="icon-verified"]').count() > 0
        or loc.locator('svg[aria-label="Verified account"]').count() > 0
    )

    # Badges / context labels (e.g., "Fan account")
    if loc.locator('text="Fan account"').count() > 0:
        post.badges.append("Fan account")

    # Avatar
    avatar_img = loc.locator('[data-testid="Tweet-User-Avatar"] img').first
    post.avatar_url = _attr(avatar_img, "src")

    # 3) Text
    text_block = loc.locator('[data-testid="tweetText"]').first
    post.text = _first_text(text_block) or ""

    # 4) Media
    media_imgs = loc.locator('[data-testid="tweetPhoto"] img')
    media_list: List[Media] = []
    try:
        n = media_imgs.count()
        for i in range(n):
            img = media_imgs.nth(i)
            src = _attr(img, "src")
            if not src:
                continue
            alt = _attr(img, "alt")
            media_list.append(Media(url=src, alt=alt, type="photo"))
    except Exception:
        pass
    post.media = media_list

    # 5) Counts (prefer aria-label on the action group; else per-button)
    aria_group = loc.locator('[role="group"][aria-label*="repl"], [role="group"][aria-label*="reply"]')
    aria_label = _attr(aria_group, "aria-label")
    counts_from_aria = _parse_counts_from_aria(aria_label) if aria_label else Counts()

    # Fallback per-button reads (reply/retweet/like) with human numbers
    def _btn_count(testid: str) -> Optional[int]:
        btn = loc.locator(f'[data-testid="{testid}"]').first
        # Count is typically in a sibling span inside the same button group
        # Use .all_text_contents() and pick the last numeric-like item.
        texts = _text_contents(btn)
        # Example: ["5.3K"] or []
        for t in reversed(texts):
            n = _human_to_int(t)
            if n is not None:
                return n
        return None

    fallback_counts = Counts(
        replies=_btn_count("reply"),
        reposts=_btn_count("retweet"),
        likes=_btn_count("like"),
        # Views button isn’t a button here; pull from analytics link if needed:
        # views often appears only in the aria-label, so we leave it None here.
    )

    # Views via analytics link (e.g., '/.../analytics' link has a count next to it sometimes)
    analytics_link = loc.locator('a[href$="/analytics"]').first
    if analytics_link.count() > 0:
        texts = _text_contents(analytics_link)
        # e.g., ["152K"] -> last numeric wins
        for t in reversed(texts):
            n = _human_to_int(t)
            if n is not None:
                fallback_counts.views = n
                break

    # Bookmarks sometimes show up as a number next to the bookmark button; try it:
    bookmark_btn = loc.locator('[data-testid="bookmark"]').first
    if bookmark_btn.count() > 0:
        texts = _text_contents(bookmark_btn)
        for t in reversed(texts):
            n = _human_to_int(t)
            if n is not None:
                fallback_counts.bookmarks = n
                break

    post.counts = _merge_counts(counts_from_aria, fallback_counts)
    return post
