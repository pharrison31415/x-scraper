#!/usr/bin/env python3

import hashlib
from typing import Optional

import const
from xpost import parse_xpost_from_article

def _article_key(page, el) -> str:
    """Build a stable key for an article: prefer DOM id/data-*; else hash of text."""
    # for attr in ("id", "data-id", "data-item-id", "data-testid", "data-article-id"):
    #     val = el.get_attribute(attr)
    #     if val:
    #         return f"{attr}:{val}"
    # Fallback: hash normalized text (works even if DOM recycles)
    text = el.inner_text() or ""
    norm = " ".join(text.split())
    return "sha1:" + hashlib.sha1(norm.encode("utf-8", errors="ignore")).hexdigest()

def stream_articles(page,
                    scroll_pause_ms: int = 1200,
                    max_idle_cycles: int = 8,
                    max_articles: Optional[int] = None):
    """
    Continuously scrolls and prints each <article>'s text exactly once,
    even if the DOM recycles items.

    - scroll_pause_ms: wait after each scroll to let content load
    - max_idle_cycles: stop after this many consecutive cycles with no new articles
    - max_articles: optional hard cap on number of articles to collect
    """
    posts = []
    seen_keys = set()
    idle_cycles = 0
    total = 0

    # Ensure we start on the target page before calling this
    page.wait_for_selector("article")  # first batch present

    while True:
        # 1) Snapshot currently visible/recently loaded articles (use Locator)
        articles = page.locator("article")
        count = articles.count()
        new_in_cycle = 0

        for i in range(count):
            art = articles.nth(i)

            # Build a stable dedupe key (use a handle just for the key)
            try:
                handle = art.element_handle()
                if handle is None:
                    continue
                key = _article_key(page, handle)  # your existing keyer that expects a handle
            except Exception:
                # Fallback: hash current text via the Locator if handle failed
                try:
                    txt = (art.inner_text() or "").strip()
                    norm = " ".join(txt.split())
                    import hashlib
                    key = "sha1:" + hashlib.sha1(norm.encode("utf-8", "ignore")).hexdigest()
                except Exception:
                    continue

            if key in seen_keys:
                continue
            seen_keys.add(key)

            try:
                # Parse with the Locator-based parser
                new_x_post = parse_xpost_from_article(art)
                posts.append(new_x_post)
                total += 1
                new_in_cycle += 1
                print(f"\n--- Article {total} ---\n{new_x_post}\n")
            except Exception as e:
                print(f"[!] Failed to parse one article: {e}")

            if max_articles and total >= max_articles:
                print(f"[i] Reached max_articles={max_articles}.")
                return

        # 2) Decide to continue or stop
        if new_in_cycle == 0:
            idle_cycles += 1
            if idle_cycles >= max_idle_cycles:
                print(f"[i] No new articles for {max_idle_cycles} cycles. Stopping.")
                return
        else:
            idle_cycles = 0

        # 3) Scroll further to trigger more loading
        page.mouse.wheel(0, 2000)
        page.wait_for_timeout(scroll_pause_ms)


def payload(page):
    
    TUCKER_CARLSON_COMMUNITY_PATH = "/i/communities/1669845440739569664"

    target_url = f"{const.SCHEME}://{const.BASE_URL}{TUCKER_CARLSON_COMMUNITY_PATH}"
    page.goto(target_url, wait_until="domcontentloaded")

    stream_articles(page)