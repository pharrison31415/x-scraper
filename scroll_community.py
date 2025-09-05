#!/usr/bin/env python3

import const
from stream_articles import stream_articles

def payload(page, community_path: const.CommunityPaths):
    target_url = f"{const.SCHEME}://{const.BASE_URL}{community_path}"
    page.goto(target_url, wait_until="domcontentloaded")

    stream_articles(page)