"""products.csv: what the owner types in Excel, and what the site may publish from it."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from products import FIELDS, ProductError, load  # noqa: E402

HEADER = ",".join(FIELDS)


def row(**kw):
    base = {"id": "", "show": "yes", "name": "Test Diya", "affiliate_link": "https://amzn.to/abc123",
            "asin": "B0TESTTEST", "short_description": "A small brass diya", "use_it_for": "Puja and festivals"}
    base.update(kw)
    return ",".join(f'"{base.get(f, "")}"' for f in FIELDS)


def write(tmp_path, *rows, encoding="utf-8-sig"):
    f = tmp_path / "products.csv"
    f.write_bytes(("\r\n".join([HEADER, *rows]) + "\r\n").encode(encoding))
    return f


def test_the_real_file_keeps_the_three_bowls_and_their_links():
    ps = load(Path(__file__).resolve().parents[1] / "products.csv")
    links = {p.id: p.affiliate_link for p in ps}
    assert links == {"kansa-bowl": "https://link.amazon/B01sWTxUZ",
                     "kansa-pedestal-bowl": "https://amzn.to/4g1ONMa",
                     "ashtadhatu-bowl": "https://www.amazon.in/dp/B0HV51SLNY?tag=snsaarogya-21"}
    assert all(p.tagline and p.uses and p.specs for p in ps)


def test_blank_id_is_made_from_the_name(tmp_path):
    (p,) = load(write(tmp_path, row(name="Brass Diya, Small")))
    assert p.id == "brass-diya-small"


def test_untagged_amazon_in_link_gets_the_owners_tag_and_asin(tmp_path):
    (p,) = load(write(tmp_path, row(affiliate_link="https://www.amazon.in/Brass-Diya/dp/B0ABCDEFGH/ref=x", asin="")))
    assert p.affiliate_link == "https://www.amazon.in/Brass-Diya/dp/B0ABCDEFGH/ref=x?tag=snsaarogya-21"
    assert p.asin == "B0ABCDEFGH"


def test_sitestripe_full_link_is_kept(tmp_path):
    link = "https://www.amazon.in/dp/B0ABCDEFGH?&linkCode=sl1&tag=snsaarogya-21&linkId=abc"
    (p,) = load(write(tmp_path, row(affiliate_link=link, asin="b0abcdefgh")))
    assert p.affiliate_link == link and p.asin == "B0ABCDEFGH"


@pytest.mark.parametrize("kw, message", [
    ({"affiliate_link": "https://www.amazon.in/dp/B0ABCDEFGH?tag=someone-21", "asin": ""}, "someone-21"),
    ({"affiliate_link": "https://www.amazon.com.au/dp/B0ABCDEFGH?tag=snsaarogya-22"}, "must be an Amazon.in link"),
    ({"affiliate_link": "https://bit.ly/abc"}, "must be an Amazon.in link"),
    ({"affiliate_link": "amzn.to/abc"}, "not a web link"),
    ({"affiliate_link": "https://www.amazon.in/s?k=diya"}, "not an Amazon.in product page"),
    ({"affiliate_link": "https://www.amazon.in/dp/B0ABCDEFGH", "asin": "B0OTHEROTH"}, "doesn't match"),
    ({"asin": ""}, "asin is empty"),
    ({"asin": "12345"}, "10 letters and digits"),
    ({"name": ""}, "name is empty"),
    ({"short_description": "Only Rs 499 today"}, "price"),
    ({"use_it_for": "Rated 4.5 stars by buyers"}, "rating"),
    ({"show": "maybe"}, "use yes or no"),
    ({"photo": "missing.jpg"}, "photo 'missing.jpg' not found"),
])
def test_bad_rows_name_the_row_and_the_problem(tmp_path, kw, message):
    with pytest.raises(ProductError) as e:
        load(write(tmp_path, row(name="Fine One", asin="B0FINEFINE"), row(**kw)))
    assert "row 3" in str(e.value) and message in str(e.value)


def test_duplicates_are_refused(tmp_path):
    with pytest.raises(ProductError, match="row 3: id 'test-diya'"):
        load(write(tmp_path, row(), row(asin="B0OTHEROTH")))
    with pytest.raises(ProductError, match="row 3: asin B0TESTTEST"):
        load(write(tmp_path, row(), row(name="Other")))


def test_hidden_rows_and_blank_lines_are_skipped(tmp_path):
    ps = load(write(tmp_path, row(), ",,,,", row(name="Old", asin="B0OLDOLDOL", show="no")))
    assert [p.id for p in ps] == ["test-diya"]
    with pytest.raises(ProductError, match="no products to show"):
        load(write(tmp_path, row(show="No")))


def test_excel_plain_csv_encoding_and_specs(tmp_path):
    f = write(tmp_path, row(material="Brass – solid", weight="80 g"), encoding="cp1252")
    (p,) = load(f)
    assert p.specs == [("Material", "Brass – solid"), ("Weight", "80 g")]


def test_new_product_photo_from_photos_folder(tmp_path):
    (tmp_path / "photos").mkdir()
    (tmp_path / "photos" / "diya.jpg").write_bytes(b"x")
    (p,) = load(write(tmp_path, row(photo="diya.jpg")))
    assert p.photo == str(tmp_path / "photos" / "diya.jpg")


def test_header_must_stay(tmp_path):
    f = tmp_path / "products.csv"
    f.write_text("name,link\nA,https://amzn.to/x\n", encoding="utf-8")
    with pytest.raises(ProductError, match="header row is missing"):
        load(f)
