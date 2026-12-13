"""Every Amazon button on the built site is exactly one of the owner's links from products.csv: nothing else."""
import os
import re
import sys
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).parent / "fixtures" / "products.csv"
sys.path.insert(0, str(SITE))


@pytest.fixture(scope="module")
def build():
    os.environ["PRODUCTS_CSV"] = str(FIXTURE)     # the same three bowls as the live file, offline (link-check.json)
    sys.modules.pop("build", None)
    import build as b
    yield b
    os.environ.pop("PRODUCTS_CSV")
    sys.modules.pop("build", None)


def test_every_product_button_is_the_csv_link_verbatim(build):
    links = [row.split(",", 1)[1].strip() for row in FIXTURE.read_text(encoding="utf-8-sig").splitlines()[1:]]
    assert [p.affiliate_link for p in build.PRODUCTS] == links
    for p in build.PRODUCTS:
        assert build.own_link(p) == p.affiliate_link


def test_guide_buttons_only_use_csv_links(build):
    from content import GUIDES
    allowed = {p.affiliate_link for p in build.PRODUCTS}
    for g in GUIDES:
        body = build.expand_shop(g["body"])
        for href in re.findall(r'href="(https?://[^"]+)"', body):
            assert href.replace("&amp;", "&") in allowed, (g["slug"], href)


def test_guide_button_for_a_product_not_in_the_csv_goes_to_the_shop(build):
    assert 'href="index.html"' in build.expand_shop("[[own:B0NOTTHERE|See it]]")


def test_unknown_marker_stops_the_build(build):
    with pytest.raises(SystemExit):
        build.expand_shop("[[shop:kansa|Search Amazon]]")


def test_audit_refuses_any_amazon_link_not_in_the_csv(build, tmp_path, monkeypatch):
    monkeypatch.setattr(build, "OUT", tmp_path)
    good = build.PRODUCTS[0].affiliate_link
    (tmp_path / "a.html").write_text(f'<a href="{good.replace("&", "&amp;")}">x</a>', encoding="utf-8")
    build.coupling_audit([good])                   # passes
    (tmp_path / "b.html").write_text('<a href="https://www.amazon.in/s?k=x&amp;tag=snsaarogya-21">y</a>'
                                     '<script>{"link": "https://link.amazon/B01sWTxUZ"}</script>', encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        build.coupling_audit([good])
    assert "b.html: https://www.amazon.in/s?k=x" in str(e.value) and "link.amazon/B01sWTxUZ" in str(e.value)


def test_home_page_is_exactly_the_csv_products_and_nothing_else(build):
    home, _ = build.home_pages([], {}, {}, ())
    assert home.count('<article class="product"') == len(build.PRODUCTS)
    for p in build.PRODUCTS:
        assert f'href="{p.id}.html"' in home           # each product has its own page
    assert 'class="cards"' not in home and "guides.html" not in home   # no guides on the home page
    assert [n for n, _ in build.NAV] == ["index.html", "guides.html", "about.html", "shortlist.html"]
