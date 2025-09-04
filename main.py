#!/usr/bin/env python3
"""
Open the sign-in page headfully with Playwright
and wait until user presses Enter in the console.
"""

from xpost import parse_xpost_from_article
from playwright.sync_api import sync_playwright

# -------- Config -------- #
SCHEME      = "https"
BASE_URL    = "x.com"
LOGIN_PATH  = "/i/flow/login"   # adjust if needed

TUCKER_CARLSON_COMMUNITY_PATH = "/i/communities/1669845440739569664"

import hashlib
from typing import Optional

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

def main():
    signin_url = f"{SCHEME}://{BASE_URL}{LOGIN_PATH}"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False, slow_mo=50)
        context = browser.new_context()
        page = context.new_page()

        print(f"[i] Opening {signin_url} in a real browser window...")
        page.goto(signin_url, wait_until="domcontentloaded")

        # Block here until user presses Enter in console
        input("\nPress [Enter] after you finish interacting with the browser...")

        # # You can inspect cookies, storage, etc. before closing:
        # cookies = context.cookies()
        # print(f"[i] Retrieved {len(cookies)} cookies from the session")
        # for c in cookies:
        #     print(f" - {c['name']}={c['value']} (domain={c['domain']})")

        target_url = f"{SCHEME}://{BASE_URL}{TUCKER_CARLSON_COMMUNITY_PATH}"
        page.goto(target_url, wait_until="domcontentloaded")

        stream_articles(page)

        browser.close()


if __name__ == "__main__":
    main()
