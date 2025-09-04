#!/usr/bin/env python3

import const
from payload import payload
from playwright.sync_api import sync_playwright


def main():
    signin_url = f"{const.SCHEME}://{const.BASE_URL}{const.LOGIN_PATH}"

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

        payload(page)

        browser.close()


if __name__ == "__main__":
    main()
