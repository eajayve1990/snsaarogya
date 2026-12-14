"""collect.py: turns product links the owner copies into products.csv rows. It never fetches Amazon pages."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from collect import Skip, append, listed, pick, to_row  # noqa: E402
from products import LinkCache, load  # noqa: E402

TARGETS = {
    "https://amzn.to/good": "https://www.amazon.in/dp/B0SHORT001?tag=snsaarogya-21",
    "https://amzn.to/other": "https://www.amazon.in/dp/B0SHORT002?tag=someoneelse-21",
    "https://amzn.to/4g1ONMa": "https://www.amazon.in/dp/B0HVCMZV5Y?tag=snsaarogya-21",
    "https://link.amazon/B058DAtoV": "https://amzlinks.in/B058DAtoV",     # what SiteStripe's Short link gives on .in
    "https://amzlinks.in/B058DAtoV": "https://www.amazon.in/Pigeon-Electric-Stainless-Shut-off-Feature/dp/B07WMS7TWB"
                                     "?pd_rd_w=07HtZ&th=1&linkCode=sl2&tag=snsaarogya-21&linkId=8fd3&ref_=as_li_ss_tl",
    "https://link.amazon/loop": "https://link.amazon/loop",
}


def cache():
    return LinkCache(None, lambda link: TARGETS[link])


def never_ask(q):
    raise AssertionError(f"asked unexpectedly: {q}")


def test_full_address_becomes_plain_tagged_link_with_name_from_address():
    got = pick("  https://www.amazon.in/Lakme-Absolute-Matte-Ultimate-Lip-Color-Argan-Oil-3-4g/dp/B0ABCDE123/"
               "ref=zg_bs_beauty_1?psc=1&tag=someoneelse-21\n")
    assert got == ("https://www.amazon.in/dp/B0ABCDE123?tag=snsaarogya-21",
                   "Lakme Absolute Matte Ultimate Lip Color Argan Oil 3 4g")


def test_australian_address_gets_the_australian_tag():
    link, name = pick("https://www.amazon.com.au/Ninja-Air-Fryer/dp/B0AUAUAU01")
    assert link == "https://www.amazon.com.au/dp/B0AUAUAU01?tag=snsaarogya-22" and name == "Ninja Air Fryer"


@pytest.mark.parametrize("text", [
    "", "hello", "https://www.amazon.com/Thing/dp/B0ABCDE123",        # US store: not on this site
    "https://www.amazon.in/s?k=kansa", "https://www.amazon.in/gp/bestsellers/beauty",
    "https://example.com/dp/B0ABCDE123", "see https://www.amazon.in/dp/B0ABCDE123", "https://amzn.to/",
    "my password is hunter2",
])
def test_other_clipboard_text_is_ignored(text):
    assert pick(text) is None


def test_address_without_name_asks_for_one():
    asked = []
    row = to_row("https://www.amazon.in/dp/B0ABCDE123", cache(), set(), lambda q: asked.append(q) or " Steel  Bottle ")
    assert row[:2] == ("Steel Bottle", "https://www.amazon.in/dp/B0ABCDE123?tag=snsaarogya-21") and len(asked) == 1


def test_short_link_is_kept_as_copied_and_checked():
    name, link, store, asin = to_row("https://amzn.to/good", cache(), set(), lambda q: "Yoga Mat")
    assert (link, store.code, asin) == ("https://amzn.to/good", "in", "B0SHORT001")
    with pytest.raises(Skip, match="someoneelse-21"):
        to_row("https://amzn.to/other", cache(), set(), never_ask)


@pytest.mark.parametrize("bad", ["Hair Oil Cures Dandruff", "Lunch Box Green", "Best Seller Watch", "Mug Rs 299"])
def test_names_the_website_would_refuse_are_asked_again(bad):
    answers = iter(["Steel Lunch Box"])
    row = to_row(f"https://www.amazon.in/{bad.replace(' ', '-')}/dp/B0ABCDE123", cache(), set(),
                 lambda q: next(answers))
    assert row[0] == "Steel Lunch Box"


def test_empty_answer_skips():
    with pytest.raises(Skip, match="no name"):
        to_row("https://www.amazon.in/dp/B0ABCDE123", cache(), set(), lambda q: "")


def test_duplicates_are_refused_per_country():
    have = set()
    to_row("https://www.amazon.in/Bottle/dp/B0ABCDE123", cache(), have, never_ask)
    with pytest.raises(Skip, match="already"):
        to_row("https://www.amazon.in/Other-Name/dp/B0ABCDE123?th=1", cache(), have, never_ask)
    assert to_row("https://www.amazon.com.au/Bottle/dp/B0ABCDE123", cache(), have, never_ask)   # other store: fine


def test_rows_already_in_products_csv_count_as_listed(tmp_path):
    f = tmp_path / "products.csv"
    f.write_bytes("name,affiliate_link\r\nKansa Bowl,https://amzn.to/4g1ONMa\r\nBroken,not a link\r\n"
                  .encode("utf-8-sig"))
    assert listed(f, cache()) == {("in", "B0HVCMZV5Y")}


def test_append_keeps_the_file_and_the_build_reads_it(tmp_path):
    f = tmp_path / "products.csv"
    before = "name,affiliate_link\r\nKansa Bowl,https://amzn.to/4g1ONMa".encode("utf-8-sig")   # no final newline
    f.write_bytes(before)
    append(f, [("Bottle, 1 litre", "https://www.amazon.in/dp/B0ABCDE123?tag=snsaarogya-21"),
               ("Air Fryer", "https://www.amazon.com.au/dp/B0AUAUAU01?tag=snsaarogya-22")])
    assert f.read_bytes().startswith(before + b"\r\n")
    products = load(f, resolve=lambda link: TARGETS[link])
    assert [(p.name, p.store.code) for p in products] == [
        ("Kansa Bowl", "in"), ("Bottle, 1 litre", "in"), ("Air Fryer", "au")]


def test_append_keeps_an_excel_cp1252_file_readable(tmp_path):
    f = tmp_path / "products.csv"
    f.write_bytes("name,affiliate_link\r\nCaf\xe9 Mug,https://www.amazon.in/dp/B0ABCDE124?tag=snsaarogya-21\r\n"
                  .encode("cp1252"))
    append(f, [("Bottle", "https://www.amazon.in/dp/B0ABCDE123?tag=snsaarogya-21")])
    assert [p.name for p in load(f)] == ["Caf\xe9 Mug", "Bottle"]


def test_sitestripe_share_link_is_kept_exactly_and_named_from_where_it_leads():
    name, link, store, asin = to_row(" https://link.amazon/B058DAtoV ", cache(), set(), never_ask)
    assert (link, asin) == ("https://link.amazon/B058DAtoV", "B07WMS7TWB")
    assert name == "Pigeon Electric Stainless Shut off Feature"


def test_share_link_that_never_reaches_amazon_is_refused():
    with pytest.raises(Skip, match="not Amazon.in"):
        to_row("https://link.amazon/loop", cache(), set(), never_ask)
