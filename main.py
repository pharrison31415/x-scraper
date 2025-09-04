#!/usr/bin/env python3
"""
Open the sign-in page headfully with Playwright
and wait until user presses Enter in the console.
"""

from playwright.sync_api import sync_playwright

# -------- Config -------- #
SCHEME      = "https"
BASE_URL    = "x.com"
LOGIN_PATH  = "/i/flow/login"   # adjust if needed

TUCKER_CARLSON_COMMUNITY_PATH = "/i/communities/1669845440739569664"


def scrape_community(page, path, max_scrolls, scroll_pause=2000):
    target_url = f"{SCHEME}://{BASE_URL}{path}"
    print(f"[i] Navigating to {target_url} ...")
    page.goto(target_url, wait_until="domcontentloaded")

    page.wait_for_selector("article")

    for i in range(max_scrolls):
        # Scroll to bottom
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        page.wait_for_timeout(scroll_pause)  # give time for new content to load
        print(f"[i] Scrolled {i+1}/{max_scrolls}")

    # Collect all articles after scrolling
    articles = page.locator("article").all_text_contents()

    print(f"[+] Found {len(articles)} <article> elements")
    for idx, text in enumerate(articles, start=1):
        print(f"\n--- Article {idx} ---\n{text}\n")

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

        # You can inspect cookies, storage, etc. before closing:
        cookies = context.cookies()
        print(f"[i] Retrieved {len(cookies)} cookies from the session")
        for c in cookies:
            print(f" - {c['name']}={c['value']} (domain={c['domain']})")

        scrape_community(page, TUCKER_CARLSON_COMMUNITY_PATH)

        browser.close()


if __name__ == "__main__":
    main()
