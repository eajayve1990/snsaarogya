"""Every Amazon button must carry the owner's Amazon.in affiliate tracking (the 2026-12-13 bug: untagged search links)."""
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import build  # noqa: E402
from content import GUIDES  # noqa: E402
from products import SHORT_HOSTS  # noqa: E402

PRODUCTS = build.PRODUCTS

TAG = "snsaarogya-21"


def tagged_or_short(url):
    u = urlsplit(url)
    if u.netloc in SHORT_HOSTS:
        return True
    return u.netloc == "www.amazon.in" and parse_qs(u.query).get("tag") == [TAG]


def test_tag_is_amazon_in():
    assert build.ASSOCIATE_TAG == TAG


def test_search_and_product_links_are_tagged():
    assert tagged_or_short(build.amazon_link("kansa bowl"))
    assert tagged_or_short(build.amazon_link(asin="B0HV51SLNY"))


def test_every_own_bowl_link_earns():
    for p in PRODUCTS:
        assert tagged_or_short(build.own_link(p)), p["id"]
        assert "sponsored" in build.own_rel(p), p["id"]


def test_guide_buttons_all_earn():
    import re
    for g in GUIDES:
        for href in re.findall(r'href="([^"]+)"', build.expand_shop(g["body"])):
            href = href.replace("&amp;", "&")
            if "amazon" in href or "amzn" in href:
                assert tagged_or_short(href), (g["slug"], href)


def test_own_marker_uses_the_affiliate_link():
    pedestal = next(p for p in PRODUCTS if p["id"] == "kansa-pedestal-bowl")
    out = build.expand_shop("[[own:kansa-pedestal-bowl|See it]]")
    assert pedestal["affiliate_link"] in out and 'rel="sponsored nofollow noopener"' in out
