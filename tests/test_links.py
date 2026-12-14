"""Every Amazon button on the built site is exactly one of the owner's links from products.csv: nothing else, and each
country's pages only link to that country's Amazon store."""
import os
import re
import sys
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1]
FIXTURE = Path(__file__).parent / "fixtures" / "products.csv"
sys.path.insert(0, str(SITE))

AU = [("Air fryer, 5 litre", "https://www.amazon.com.au/dp/B0AUAUAU01?tag=snsaarogya-22"),
      ("Stainless steel tiffin", "https://www.amazon.com.au/dp/B0AUAUAU02/?tag=snsaarogya-22&linkCode=ll1&th=1")]


@pytest.fixture(scope="module")
def build():
    os.environ["PRODUCTS_CSV"] = str(FIXTURE)     # the same three bowls as the live file, offline (link-check.json)
    sys.modules.pop("build", None)
    import build as b
    yield b
    os.environ.pop("PRODUCTS_CSV")
    sys.modules.pop("build", None)


@pytest.fixture
def two_countries(build, tmp_path, monkeypatch):
    """The fixture's three Amazon.in bowls plus two Amazon.com.au products."""
    from content import DETAILS
    from products import load
    csv = tmp_path / "products.csv"
    csv.write_text(FIXTURE.read_text(encoding="utf-8-sig") + "".join(f'"{n}",{l}\n' for n, l in AU), encoding="utf-8")
    monkeypatch.setattr(build, "PRODUCTS", load(csv, DETAILS, SITE / "link-check.json", resolve=None))
    return build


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


def test_guide_button_for_a_product_not_in_the_csv_goes_to_the_products(build):
    assert 'href="index.html"' in build.expand_shop("[[own:B0NOTTHERE|See it]]")


def test_unknown_marker_stops_the_build(build):
    with pytest.raises(SystemExit):
        build.expand_shop("[[shop:kansa|Search Amazon]]")


def test_audit_refuses_any_amazon_link_not_in_the_csv(build, tmp_path, monkeypatch):
    monkeypatch.setattr(build, "OUT", tmp_path)
    good = build.PRODUCTS[0].affiliate_link
    (tmp_path / "a.html").write_text(f'<a href="{good.replace("&", "&amp;")}">x</a>', encoding="utf-8")
    build.coupling_audit([("in", good)])                   # passes
    (tmp_path / "b.html").write_text('<a href="https://www.amazon.in/s?k=x&amp;tag=snsaarogya-21">y</a>'
                                     '<script>{"link": "https://link.amazon/B01sWTxUZ"}</script>', encoding="utf-8")
    with pytest.raises(SystemExit) as e:
        build.coupling_audit([("in", good)])
    assert "b.html: https://www.amazon.in/s?k=x" in str(e.value) and "link.amazon/B01sWTxUZ" in str(e.value)


def test_audit_refuses_a_link_on_the_wrong_countrys_page(build, tmp_path, monkeypatch):
    monkeypatch.setattr(build, "OUT", tmp_path)
    india, aus = build.PRODUCTS[0].affiliate_link, AU[0][1]
    (tmp_path / "au").mkdir()
    (tmp_path / "index.html").write_text(f'<a href="{india}">x</a><a href="{aus}">y</a>', encoding="utf-8")
    (tmp_path / "au" / "x.html").write_text(f'<a href="{aus}">y</a>', encoding="utf-8")
    links = [("in", india), ("au", aus)]
    build.coupling_audit(links)                            # the home page may show both countries
    (tmp_path / "au" / "y.html").write_text(f'<a href="{india}">x</a>', encoding="utf-8")
    with pytest.raises(SystemExit, match="au/y.html"):
        build.coupling_audit(links)


def test_home_page_is_exactly_the_csv_products_and_nothing_else(build):
    home = build.home_body({}, ())
    assert home.count('<article class="product') == len(build.PRODUCTS)
    for p in build.PRODUCTS:
        assert f'href="in/{p.id}.html"' in home            # each product has its own page in its country's folder
    assert 'class="cards"' not in home and "guides.html" not in home   # no guides on the home page
    assert [n for _, n in build.nav_items()] == ["Home", "India", "Information", "About", "Shortlist"]


def test_full_build_with_two_countries(two_countries, tmp_path, monkeypatch):
    b = two_countries
    out = tmp_path / "site"
    monkeypatch.setattr(b, "OUT", out)
    b.main()                                               # also runs the claims scan and both link audits
    home = (out / "index.html").read_text(encoding="utf-8")
    assert 'data-country="in"' in home and 'data-country="au"' in home
    assert [n for _, n in b.nav_items()] == ["Home", "India", "Australia", "Information", "About", "Shortlist"]
    au = (out / "au" / "index.html").read_text(encoding="utf-8")
    assert au.count('<article class="product') == 2 and "amazon.in" not in au and 'lang="en-AU"' in au
    assert 'href="../style.css"' in au and 'hreflang="en-IN"' in au
    page = (out / "au" / "air-fryer-5-litre.html").read_text(encoding="utf-8")
    assert f'href="{AU[0][1]}"' in page and "Buy on Amazon.com.au" in page and "Sold by us" not in page
    india = (out / "in" / "index.html").read_text(encoding="utf-8")
    assert india.count('<article class="product') == 3 and "amazon.com.au" not in india
    assert "Sold by us on Amazon.in" in (out / "in" / "kansa-bowl.html").read_text(encoding="utf-8")
    stub = (out / "kansa-bowl.html").read_text(encoding="utf-8")   # the old address forwards to the new page
    assert 'http-equiv="refresh" content="0; url=in/kansa-bowl.html"' in stub
    shortlist = (out / "shortlist.html").read_text(encoding="utf-8")
    assert '"au:B0AUAUAU01"' in shortlist and '"in:B0HVCF3W8T"' in shortlist
    sitemap = (out / "sitemap.xml").read_text(encoding="utf-8")
    assert f"{b.BASE_URL}au/</loc>" in sitemap and f"{b.BASE_URL}au/air-fryer-5-litre</loc>" in sitemap
    assert ".html" not in sitemap and f"{b.BASE_URL}kansa-bowl<" not in sitemap      # Cloudflare's addresses, no stubs
    assert f'<link rel="canonical" href="{b.BASE_URL}in/kansa-bowl">' in stub


def test_audit_reads_the_host_not_the_word_amazon(build):
    found = build.AMAZON_URL.findall(
        '<link rel="canonical" href="https://snsaarogya.com/in/amazon-brand-presto-garbage-bags">'
        '<a href="https://www.amazon.com.au/dp/B0AUAUAU01?tag=x">a</a> <img src="https://m.media-amazon.com/images/I/x.jpg">'
        ' https://link.amazon/B058DAtoV https://amzn.to/4g1 https://a.co/d/xyz https://amazon.in/dp/B0HVCF3W8T')
    assert found == ["https://www.amazon.com.au/dp/B0AUAUAU01?tag=x", "https://m.media-amazon.com/images/I/x.jpg",
                     "https://link.amazon/B058DAtoV", "https://amzn.to/4g1", "https://a.co/d/xyz",
                     "https://amazon.in/dp/B0HVCF3W8T"]
