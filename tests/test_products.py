"""products.csv: two columns from the owner (name, affiliate_link), strictly tied to the Buy buttons, for Amazon.in
and Amazon.com.au."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from content import DETAILS  # noqa: E402
from products import ProductError, load  # noqa: E402

KANSA_FULL = ("https://www.amazon.in/dp/B0HVCF3W8T?linkCode=sl2&tag=snsaarogya-21"
              "&linkId=c748e09b7305b2b0dae2446025e172cd&ref_=as_li_ss_tl")
PEDESTAL_SHORT = "https://amzn.to/4g1ONMa"
TARGETS = {   # where each short link points (what Amazon's redirect says)
    PEDESTAL_SHORT: "https://www.amazon.in/dp/B0HVCMZV5Y?&linkCode=sl2&tag=snsaarogya-21&linkId=8eae&ref_=as_li_ss_tl",
    "https://amzn.to/othertag": "https://www.amazon.in/dp/B0HVCMZV5Y?tag=someoneelse-21",
    "https://amzn.to/notag": "https://www.amazon.in/dp/B0HVCMZV5Y",
    "https://amzn.to/au": "https://www.amazon.com.au/dp/B0AUAUAU01?tag=snsaarogya-22",
    "https://amzn.to/au-in-tag": "https://www.amazon.com.au/dp/B0AUAUAU01?tag=snsaarogya-21",
    "https://amzn.to/us": "https://www.amazon.com/dp/B0AUAUAU01?tag=snsaarogya-20",
    "https://amzn.to/search": "https://www.amazon.in/s?k=kansa&tag=snsaarogya-21",
    "https://amzn.to/newthing": "https://www.amazon.in/dp/B0NEWNEW01?tag=snsaarogya-21",
    # SiteStripe's Short link on Amazon.in (Dec 2026): link.amazon -> amzlinks.in -> the product page
    "https://link.amazon/B058DAtoV": "https://amzlinks.in/B058DAtoV",
    "https://amzlinks.in/B058DAtoV": "https://www.amazon.in/Pigeon-Electric-Stainless-Shut-off-Feature/dp/B07WMS7TWB"
                                     "?pd_rd_w=07HtZ&th=1&linkCode=sl2&tag=snsaarogya-21&linkId=8fd3&ref_=as_li_ss_tl",
    "https://link.amazon/elsewhere": "https://www.amazon.com/dp/B0AUAUAU01?tag=snsaarogya-20",
}
calls = []


def fake_resolve(link):
    calls.append(link)
    return TARGETS[link]


def write(tmp_path, *rows, extra_header="", encoding="utf-8-sig"):
    f = tmp_path / "products.csv"
    lines = ["name,affiliate_link" + extra_header] + [f'"{n}","{l}"' for n, l in rows]
    f.write_bytes(("\r\n".join(lines) + "\r\n").encode(encoding))
    return f


def go(tmp_path, *rows, **kw):
    return load(write(tmp_path, *rows, **kw), DETAILS, tmp_path / "link-check.json", fake_resolve)


def test_buttons_use_the_link_exactly_as_typed_and_details_come_from_the_asin(tmp_path):
    ps = go(tmp_path, ("Snsaarogya Kansa Bowl", KANSA_FULL), ("Snsaarogya Kansa Pedestal Bowl", PEDESTAL_SHORT))
    assert [(p.asin, p.affiliate_link, p.id) for p in ps] == [
        ("B0HVCF3W8T", KANSA_FULL, "kansa-bowl"), ("B0HVCMZV5Y", PEDESTAL_SHORT, "kansa-pedestal-bowl")]
    assert all(p.has_details and p.tagline and p.specs for p in ps)


def test_short_links_are_checked_once_and_remembered(tmp_path):
    calls.clear()
    go(tmp_path, ("Kansa Pedestal Bowl", PEDESTAL_SHORT))
    go(tmp_path, ("Kansa Pedestal Bowl", PEDESTAL_SHORT))
    assert calls == [PEDESTAL_SHORT]
    assert json.loads((tmp_path / "link-check.json").read_text())[PEDESTAL_SHORT].startswith("https://www.amazon.in/dp/B0HVCMZV5Y")


def test_new_product_needs_only_name_and_link(tmp_path):
    (p,) = go(tmp_path, ("Snsaarogya Brass Diya", "https://amzn.to/newthing"))
    assert (p.asin, p.id, p.has_details, p.tagline, p.specs) == ("B0NEWNEW01", "snsaarogya-brass-diya", False, "", [])
    assert (p.store.code, p.own, p.key) == ("in", False, "in:B0NEWNEW01")


def test_the_store_and_country_come_from_where_the_link_opens(tmp_path):
    au_full = "https://www.amazon.com.au/dp/B0AUAUAU02/?tag=snsaarogya-22&linkCode=ll1"
    ps = go(tmp_path, ("Snsaarogya Kansa Bowl", KANSA_FULL), ("Air fryer, 5 litre", "https://amzn.to/au"),
            ("Chef's knife", au_full))
    assert [(p.store.code, p.store.name, p.asin, p.own) for p in ps] == [
        ("in", "Amazon.in", "B0HVCF3W8T", True), ("au", "Amazon.com.au", "B0AUAUAU01", False),
        ("au", "Amazon.com.au", "B0AUAUAU02", False)]
    assert [p.affiliate_link for p in ps] == [KANSA_FULL, "https://amzn.to/au", au_full]
    assert [p.id for p in ps] == ["kansa-bowl", "air-fryer-5-litre", "chef-s-knife"]


def test_the_same_product_may_be_listed_in_two_countries(tmp_path):
    ps = go(tmp_path, ("Air fryer", "https://www.amazon.in/dp/B0AUAUAU01?tag=snsaarogya-21"),
            ("Air fryer", "https://amzn.to/au"))
    assert [p.key for p in ps] == ["in:B0AUAUAU01", "au:B0AUAUAU01"]


def test_extra_columns_are_ignored_and_excel_encoding_is_read(tmp_path):
    f = tmp_path / "products.csv"
    f.write_bytes("name,affiliate_link,notes\r\nKansa Bowl – big,{},anything\r\n".format(KANSA_FULL).encode("cp1252"))
    (p,) = load(f, DETAILS, None, fake_resolve)
    assert p.name == "Kansa Bowl – big"


@pytest.mark.parametrize("name, link, message", [
    ("Air fryer", "https://link.amazon/elsewhere", "not Amazon.in or Amazon.com.au"),
    ("Kansa Bowl", "https://link.amazon/", "missing the part after link.amazon/"),
    ("Kansa Bowl " + "x" * 200, KANSA_FULL, "keep it under 200"),
    ("Kansa Pedestal Bowl", "https://amzn.to/othertag", "carries tag someoneelse-21"),
    ("Kansa Pedestal Bowl", "https://amzn.to/notag", "carries no tag"),
    ("Air fryer", "https://amzn.to/au-in-tag", "snsaarogya-21 is your Amazon.in tag"),
    ("Air fryer", "https://www.amazon.in/dp/B0AUAUAU01?tag=snsaarogya-22", "snsaarogya-22 is your Amazon.com.au tag"),
    ("Air fryer", "https://amzn.to/us", "not Amazon.in or Amazon.com.au"),
    ("Air fryer", "https://www.amazon.com/dp/B0AUAUAU01?tag=snsaarogya-20", "not www.amazon.com"),
    ("Kansa Pedestal Bowl", "https://amzn.to/search", "doesn't open a product page"),
    ("Kansa Bowl", "https://www.amazon.in/dp/B0HVCF3W8T", "carries no tag"),
    ("Kansa Bowl", "https://bit.ly/abc", "not bit.ly"),
    ("Kansa Bowl", "www.amazon.in/dp/B0HVCF3W8T?tag=snsaarogya-21", "should start with https://"),
    ("Kansa Bowl", "", "affiliate_link is empty"),
    ("", KANSA_FULL, "name is empty"),
    ("Kansa Bowl only Rs 499", KANSA_FULL, "price"),
    # name and link swapped or mixed up (the 2026-12-13 mix-up: a Kansa title given for the Ashtadhatu link)
    ("Snsaarogya Kansa Bowl Bell Metal Katori 12.5 cm 240 g",
     "https://www.amazon.in/dp/B0HV51SLNY?tag=snsaarogya-21", "doesn't fit the link"),
    ("Snsaarogya Kansa Pedestal Bowl", KANSA_FULL, "doesn't fit the link"),
    ("Snsaarogya Kansa Bowl", PEDESTAL_SHORT, "doesn't fit the link"),
])
def test_bad_rows_are_refused_with_the_row_number(tmp_path, name, link, message):
    with pytest.raises(ProductError) as e:
        go(tmp_path, ("Snsaarogya Brass Diya", "https://amzn.to/newthing"), (name, link))
    assert "row 3" in str(e.value) and message in str(e.value)


def test_the_same_product_twice_is_refused(tmp_path):
    with pytest.raises(ProductError, match="row 3: this link opens the same product as row 2"):
        go(tmp_path, ("Kansa Pedestal Bowl", PEDESTAL_SHORT),
           ("Kansa Pedestal Bowl", "https://www.amazon.in/dp/B0HVCMZV5Y?tag=snsaarogya-21"))


def test_header_must_have_the_two_columns(tmp_path):
    f = tmp_path / "products.csv"
    f.write_text("product,link\nA,https://amzn.to/x\n", encoding="utf-8")
    with pytest.raises(ProductError, match="headings name,affiliate_link"):
        load(f, DETAILS, None, fake_resolve)


def test_sitestripe_share_link_and_amazon_title_are_kept_exactly(tmp_path):
    title = ("Pigeon Amaze Plus Electric Kettle 1.5 L, 1300 Watt, Stainless Steel Body with Auto Shut-off Feature "
             "Used for Boiling Water - (Silver)")
    (p,) = go(tmp_path, (title, "https://link.amazon/B058DAtoV"))
    assert (p.name, p.affiliate_link, p.asin, p.store.code) == (title, "https://link.amazon/B058DAtoV", "B07WMS7TWB", "in")
