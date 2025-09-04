#!/usr/bin/env python3
"""
Login to site using a persistent requests.Session.

Reads credentials from a .env file:
  USERNAME=your_username
  PASSWORD=your_password

Usage:
  python login_testydomain.py
"""

from dataclasses import dataclass
from typing import Dict, Optional
import os
import sys
import re
import json

import requests
from bs4 import BeautifulSoup
from dotenv import load_dotenv

# -------- Config -------- #

SCHEME      = "https"
BASE_URL    = "x.com"
LOGIN_PATH  = "/i/flow/login"   # adjust if needed
VERIFY_PATH = "/home"           # a page that indicates you're logged in
TIMEOUT     = 10                # seconds


@dataclass
class Credentials:
    username: str
    password: str


def load_credentials() -> Credentials:
    load_dotenv()

    username = os.getenv("USERNAME")
    password = os.getenv("PASSWORD")

    missing = [k for k, v in {
        "USERNAME": username,
        "PASSWORD": password
    }.items() if not v]

    if missing:
        raise SystemExit(
            f"Missing required env vars: {', '.join(missing)}.\n"
            "Create a .env file with:\n"
            "  USERNAME=your_username\n"
            "  PASSWORD=your_password\n"
        )

    return Credentials(username=username, password=password)


def default_headers() -> Dict[str, str]:
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": f"{BASE_URL}/",
    }


def extract_hidden_inputs(html: str) -> Dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    payload = {}
    for inp in soup.select("form input[type='hidden']"):
        name = inp.get("name")
        value = inp.get("value", "")
        if name:
            payload[name] = value
    return payload


def try_get_csrf_from_common_places(html: str, cookies: requests.cookies.RequestsCookieJar) -> Optional[str]:
    soup = BeautifulSoup(html, "html.parser")

    for name in ("csrfmiddlewaretoken", "csrf_token", "_csrf", "__RequestVerificationToken", "_token"):
        el = soup.find("input", {"name": name})
        if el and el.get("value"):
            return el["value"]

    meta = soup.find("meta", {"name": re.compile(r"csrf", re.I)})
    if meta and meta.get("content"):
        return meta["content"]

    for cookie_name in ("csrftoken", "XSRF-TOKEN", "CSRF-TOKEN"):
        if cookie_name in cookies:
            return cookies.get(cookie_name)

    return None


def login(session: requests.Session, creds: Credentials) -> requests.Response:
    login_url = f"{SCHEME}://{BASE_URL}{LOGIN_PATH}"

    r_get = session.get(login_url, headers=default_headers(), timeout=TIMEOUT)
    r_get.raise_for_status()

    payload = extract_hidden_inputs(r_get.text)

    username_field_candidates = ["username", "email", "login", "user"]
    password_field_candidates = ["password", "pass", "pwd"]

    user_field = next((n for n in username_field_candidates if n not in payload), "username")
    pass_field = next((n for n in password_field_candidates if n not in payload), "password")

    payload[user_field] = creds.username
    payload[pass_field] = creds.password

    csrf = try_get_csrf_from_common_places(r_get.text, session.cookies)
    if csrf is not None:
        for k in ("csrfmiddlewaretoken", "csrf_token", "_csrf", "__RequestVerificationToken", "_token"):
            if k in r_get.text or k in payload:
                payload[k] = csrf
                break

    headers = default_headers() | {
        "Origin": BASE_URL,
        "Referer": login_url,
        "Content-Type": "application/x-www-form-urlencoded",
    }

    r_post = session.post(login_url, data=payload, headers=headers, timeout=TIMEOUT, allow_redirects=True)
    r_post.raise_for_status()

    return r_post


def verify_login(session: requests.Session, creds: Credentials) -> bool:
    verify_url = f"{SCHEME}://{BASE_URL}{VERIFY_PATH}"
    r = session.get(verify_url, headers=default_headers(), timeout=TIMEOUT)
    r.raise_for_status()

    text = r.text.lower()
    indicators = ["logout", "sign out", "log out", "my account", "dashboard", creds.username.lower()]
    return any(tok in text for tok in indicators)


def main():
    creds = load_credentials()
    session = requests.Session()
    session.headers.update(default_headers())

    # try:
    if True:
        print(f"[i] Logging in to {BASE_URL}{LOGIN_PATH} as {creds.username!r} ...")
        r_post = login(session, creds)
        logged_in = verify_login(session, creds)

        result = {
            "login_url": f"{SCHEME}://{BASE_URL}{LOGIN_PATH}",
            "status_code": r_post.status_code,
            "final_url": r_post.url,
            "logged_in": logged_in,
            "cookies": {c.name: c.value for c in session.cookies},
        }

        print(json.dumps(result, indent=2))

        with open("after_login.html", "w", encoding="utf-8") as f:
            f.write(r_post.text)
        print("[i] Saved response HTML to after_login.html")

    # except requests.HTTPError as e:
    #     print(f"[!] HTTP error: {e} (status={getattr(e.response, 'status_code', 'unknown')})")
    #     sys.exit(1)
    # except Exception as e:
    #     print(f"[!] Unexpected error: {e}")
    #     sys.exit(1)


if __name__ == "__main__":
    main()
