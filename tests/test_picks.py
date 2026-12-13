"""Rules for picks.csv: tagged amazon.com.au product links only, and no prices, ratings or deal claims."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from picks import ASSOCIATE_TAG, PickError, check_link, check_text, load  # noqa: E402

ASIN = "B0ABCDE123"
SITESTRIPE = (f"https://www.amazon.com.au/dp/{ASIN}?&linkCode=ll1&tag={ASSOCIATE_TAG}"
              "&linkId=0123456789abcdef&language=en_AU&ref_=as_li_ss_tl")


@pytest.mark.parametrize("link", [
    SITESTRIPE,
    f"https://www.amazon.com.au/Kansa-Bowl-Handmade/dp/{ASIN}/ref=sr_1_1?tag={ASSOCIATE_TAG}",
    f"https://www.amazon.com.au/gp/product/{ASIN}?tag={ASSOCIATE_TAG}",
])
def test_full_tagged_product_links_pass(link):
    assert check_link(link) == ASIN


@pytest.mark.parametrize("link, why", [
    (SITESTRIPE.replace("amazon.com.au", "amazon.in"), "other store"),
    (SITESTRIPE.replace("amazon.com.au", "amazon.com"), "other store"),
    (SITESTRIPE.replace("https://", "http://"), "not https"),
    ("https://amzn.to/3abcXYZ", "short link"),
    (f"https://www.amazon.com.au/dp/{ASIN}", "no tag"),
    (f"https://www.amazon.com.au/dp/{ASIN}?tag=someone-else-22", "wrong tag"),
    (f"https://www.amazon.com.au/dp/{ASIN}?tag={ASSOCIATE_TAG}&tag=x-22", "two tags"),
    (f"https://www.amazon.com.au/s?k=kansa+bowl&tag={ASSOCIATE_TAG}", "search page"),
    (f"https://www.amazon.com.au.evil.example/dp/{ASIN}?tag={ASSOCIATE_TAG}", "look-alike host"),
    (f"javascript:alert(1)//https://www.amazon.com.au/dp/{ASIN}?tag={ASSOCIATE_TAG}", "script url"),
])
def test_other_links_are_refused(link, why):
    with pytest.raises(PickError):
        check_link(link)


@pytest.mark.parametrize("text", [
    "Only $24.99 this week", "A$30 and worth it", "Was AUD 40", "₹500 in India", "Rated 4.5 stars",
    "4.7/5 stars from buyers", "30% off right now", "Over 2,000 reviews", "The cheapest Kansa set", "A #1 best seller",
])
def test_prices_ratings_and_deals_are_refused(text):
    with pytest.raises(PickError):
        check_text("why", text, 220)


@pytest.mark.parametrize("text", [
    "Heavy, plain katori set that is easy to polish; good first piece of Kansa.",
    "Set of 2 pairs, 2 sizes, hand wash only.",
    "Good for 4 people at a small puja.",
])
def test_plain_reasons_pass(text):
    assert check_text("why", text, 220) == text


def write_csv(tmp, rows):
    p = tmp / "picks.csv"
    p.write_text("amazon_link,name,category,why,guide\n" + "".join(",".join(r) + "\n" for r in rows), encoding="utf-8")
    return p


def test_load_reads_rows_and_names_the_bad_row(tmp_path):
    good = [SITESTRIPE, "Kansa katori", "Kansa and bell metal", "Plain and heavy.", "kansa-care"]
    picks = load(write_csv(tmp_path, [good]), {"kansa-care"})
    assert [(p.asin, p.name, p.guide) for p in picks] == [(ASIN, "Kansa katori", "kansa-care")]
    with pytest.raises(PickError, match="row 3"):
        load(write_csv(tmp_path, [good, good]), {"kansa-care"})          # same product twice
    with pytest.raises(PickError, match="guide"):
        load(write_csv(tmp_path, [good]), set())                          # unknown guide slug


def test_optional_photo_must_be_an_existing_image(tmp_path):
    p = tmp_path / "picks.csv"
    row = f"{SITESTRIPE},Kansa katori,Kansa,Plain and heavy.,,"
    (tmp_path / "mine.jpg").write_bytes(b"x")
    p.write_text("amazon_link,name,category,why,guide,photo\n" + row + "mine.jpg\n", encoding="utf-8")
    assert load(p)[0].photo == str(tmp_path / "mine.jpg")
    p.write_text("amazon_link,name,category,why,guide,photo\n" + row + "missing.jpg\n", encoding="utf-8")
    with pytest.raises(PickError, match="photo"):
        load(p)


def test_empty_or_missing_file_means_no_picks(tmp_path):
    assert load(tmp_path / "none.csv") == []
    assert load(write_csv(tmp_path, [])) == []
