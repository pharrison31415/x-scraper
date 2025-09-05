#!/usr/bin/env python3

import const
import scroll_community

def payload(page):
    return scroll_community.payload(page, const.CommunityPaths.CONSERVATIVE_FUN)