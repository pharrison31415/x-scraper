#!/usr/bin/env python3

from __future__ import annotations
from dataclasses import dataclass, field
from typing import List, Optional
from urllib.parse import urljoin
import re
from playwright.sync_api import Locator

from utils import attr, first_text, get_handle_from_status_url, human_to_int, int_to_human, fmt_time, text_contents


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

    def __str__(self):
        parts = []
        if self.replies is not None:
            parts.append(f"Replies: {int_to_human(self.replies)}")
        if self.reposts is not None:
            parts.append(f"Reposts: {int_to_human(self.reposts)}")
        if self.likes is not None:
            parts.append(f"Likes: {int_to_human(self.likes)}")
        if self.bookmarks is not None:
            parts.append(f"Bookmarks: {int_to_human(self.bookmarks)}")
        if self.views is not None:
            parts.append(f"Views: {int_to_human(self.views)}")
        return " | ".join(parts) if parts else "—"
    

def parse_counts_from_aria(label: str) -> Counts:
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
        num = human_to_int(m.group(1)) if m else None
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


def merge_counts(primary: Counts, fallback: Counts) -> Counts:
    return Counts(
        replies=primary.replies if primary.replies is not None else fallback.replies,
        reposts=primary.reposts if primary.reposts is not None else fallback.reposts,
        likes=primary.likes if primary.likes is not None else fallback.likes,
        bookmarks=primary.bookmarks if primary.bookmarks is not None else fallback.bookmarks,
        views=primary.views if primary.views is not None else fallback.views,
    )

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

        when = fmt_time(self.created_at_iso)
        url = self.url or ""
        meta_line = " · ".join([p for p in (when, url) if p])

        # post body (collapse whitespace)
        body = (self.text or "").strip()

        # media summary (up to 3; show alt text if present)
        media_line = ""
        if self.media:
            items = []
            for m in self.media[:3]:
                alt = (m.alt or "").strip()
                if alt:
                    # collapse internal whitespace
                    alt = " ".join(alt.split())
                    items.append(f"{alt}" + (f" ({m.url})" if m.url else ""))
                elif m.url:
                    items.append(m.url)

            extra = max(0, len(self.media) - len(self.media[:3]))
            if items:
                media_line = "Media: " + ", ".join(items) + (f" (+{extra} more)" if extra > 0 else "")

        counts_line = str(self.counts) if self.counts else ""

        lines = [l for l in (who, meta_line, body, media_line, counts_line) if l]
        return "\n".join(lines) if lines else f"XPost(id={self.post_id or '—'})"


def parse_xpost_from_article(loc: Locator, base_url: str = "https://x.com") -> XPost:
    """
    Extracts a single post from an <article> ElementHandle (Playwright).
    """
    post = XPost()

    # 1) Core URLs / IDs / time
    time_el = loc.locator("time").first
    post.created_at_iso = attr(time_el, "datetime")

    # Find the canonical status link (usually adjacent to <time>)
    status_a = loc.locator('a[href*="/status/"]').first
    status_href = attr(status_a, "href")
    if status_href:
        post.url = urljoin(base_url, status_href)
        # Extract id: .../status/123?...
        m = re.search(r"/status/(\d+)", status_href)
        if m:
            post.post_id = m.group(1)
        # Handle from status URL is very reliable
        post.author_handle = get_handle_from_status_url(status_href)

    # 2) Author bits
    # Display name: prefer the <div dir="ltr"> under [data-testid="User-Name"] that doesn't start with '@'
    user_block = loc.locator('[data-testid="User-Name"]').first
    # grab all visible text lines
    name_candidates = text_contents(user_block)
    if name_candidates:
        # Pick the first that doesn't start with '@' and isn't just punctuation
        post.author_display_name = next((t for t in name_candidates if not t.startswith("@") and t not in ("·",)), None)

    # Author URL (profile)
    profile_a = user_block.locator('a[href^="/"]:not([href*="/status/"])').first
    profile_href = attr(profile_a, "href")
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
    post.avatar_url = attr(avatar_img, "src")

    # 3) Text
    text_block = loc.locator('[data-testid="tweetText"]').first
    post.text = first_text(text_block) or ""

    # 4) Media
    media_imgs = loc.locator('[data-testid="tweetPhoto"] img')
    media_list: List[Media] = []
    try:
        n = media_imgs.count()
        for i in range(n):
            img = media_imgs.nth(i)
            src = attr(img, "src")
            if not src:
                continue
            alt = attr(img, "alt")
            media_list.append(Media(url=src, alt=alt, type="photo"))
    except Exception:
        pass
    post.media = media_list

    # 5) Counts (prefer aria-label on the action group; else per-button)
    aria_group = loc.locator('[role="group"][aria-label*="repl"], [role="group"][aria-label*="reply"]')
    aria_label = attr(aria_group, "aria-label")
    counts_from_aria = parse_counts_from_aria(aria_label) if aria_label else Counts()

    # Fallback per-button reads (reply/retweet/like) with human numbers
    def _btn_count(testid: str) -> Optional[int]:
        btn = loc.locator(f'[data-testid="{testid}"]').first
        # Count is typically in a sibling span inside the same button group
        # Use .all_text_contents() and pick the last numeric-like item.
        texts = text_contents(btn)
        # Example: ["5.3K"] or []
        for t in reversed(texts):
            n = human_to_int(t)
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
        texts = text_contents(analytics_link)
        # e.g., ["152K"] -> last numeric wins
        for t in reversed(texts):
            n = human_to_int(t)
            if n is not None:
                fallback_counts.views = n
                break

    # Bookmarks sometimes show up as a number next to the bookmark button; try it:
    bookmark_btn = loc.locator('[data-testid="bookmark"]').first
    if bookmark_btn.count() > 0:
        texts = text_contents(bookmark_btn)
        for t in reversed(texts):
            n = human_to_int(t)
            if n is not None:
                fallback_counts.bookmarks = n
                break

    post.counts = merge_counts(counts_from_aria, fallback_counts)
    return post
