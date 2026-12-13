"""Amazon.com.au picks for the Picks page and the visitor's shortlist, loaded from picks.csv and checked on every build.

How to add a pick (owner):
  1. Sign in to Associates Central, open the product on www.amazon.com.au, and in the SiteStripe bar choose
     Get link > Text > Full link. Copy it.
  2. Add a row to picks.csv: amazon_link, name, category, why, guide.
       name      your own short name for the product (not Amazon's title text)
       category  a group heading on the Picks page, e.g. "Kansa and bell metal"
       why       one honest sentence, in your own words, on why you picked it
       guide     optional: the slug of a guide that relates to it, e.g. kansa-care
       photo     optional column: a photo YOU took of the product (file path, absolute or relative to picks.csv).
                 Amazon's own product photos can't be used on the site until the Creators API is available.
  3. Run build.py. It stops with a clear message if a row breaks a rule below.

Rules enforced here (Amazon Associates AU Operating Agreement and Program Policies, read 2026-12-11/12):
  - Full links only, on www.amazon.com.au, with this account's tag. Links that are "not properly formatted"
    earn nothing, and short links can't be checked, so amzn.to links are refused.
  - No prices, star ratings or review counts: they may only be shown from Amazon's API data feed (Creators API),
    which needs 10 qualifying sales in 30 days. The Picks page says "check the price on Amazon.com.au" instead.
  - No Amazon images or Amazon description text: names and reasons are written by the owner.

Not enabled: Amazon's "Add to Cart form" (one click puts every shortlist item into the visitor's Amazon cart). Its
official documentation page now redirects to the PA-API 5 deprecation notice (checked 2026-12-12), so its URL format
can't be confirmed. VERIFY it against current Amazon documentation before adding it.
"""
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

STORE_HOST = "www.amazon.com.au"
ASSOCIATE_TAG = "snsaarogya-22"        # Amazon Associates store ID for amazon.com.au (confirmed by the owner 2026-12-11)
FIELDS = ["amazon_link", "name", "category", "why", "guide"]        # plus the optional "photo" column
PHOTO_TYPES = (".jpg", ".jpeg", ".png", ".webp")
ASIN_PATH = re.compile(r"^/(?:[^/]+/)?(?:dp|gp/product)/([A-Z0-9]{10})(?:[/?]|$)")
# prices, ratings and deal language: only Amazon's own data feed may supply these
FORBIDDEN = re.compile(
    r"(?:A?\$|₹|\b(?:AUD|USD|INR|Rs\.?))\s?\d"
    r"|\d(?:\.\d)?\s*(?:/\s*5\s*)?(?:stars?|★)"
    r"|\d+\s*%\s*off|\b(?:reviews?|ratings?)\b\s*:?\s*\d|\d[\d,]*\s+(?:reviews|ratings)\b"
    r"|\b(?:cheapest|lowest price|best price|on sale|best\s?seller)\b|#\s?1\b", re.I)


class PickError(ValueError):
    pass


@dataclass(frozen=True)
class Pick:
    asin: str
    link: str
    name: str
    category: str
    why: str
    guide: str
    photo: str = ""

    @property
    def sample(self):
        return "SAMPLE" in self.asin


def check_link(link):
    """Return the ASIN of a full amazon.com.au product link that carries this account's tag, or raise PickError."""
    u = urlsplit(link.strip())
    if u.scheme != "https" or u.netloc != STORE_HOST:
        raise PickError(f"link must start with https://{STORE_HOST}/ (got {u.scheme}://{u.netloc}). "
                        "Short links such as amzn.to can't be checked: use SiteStripe > Text > Full link.")
    m = ASIN_PATH.match(u.path)
    if not m:
        raise PickError("link must be a product page (.../dp/ASIN...), not a search or store page")
    tags = parse_qs(u.query).get("tag", [])
    if tags != [ASSOCIATE_TAG]:
        raise PickError(f"link must carry tag={ASSOCIATE_TAG} exactly once (found {tags or 'no tag'}). "
                        "Copy it from SiteStripe while signed in to Associates Central.")
    return m.group(1)


def check_text(field, text, limit):
    text = " ".join(text.split())
    if not text:
        raise PickError(f"{field} is empty")
    if len(text) > limit:
        raise PickError(f"{field} is {len(text)} characters; keep it under {limit}")
    if FORBIDDEN.search(text):
        raise PickError(f"{field} mentions a price, rating, review count or deal ({FORBIDDEN.search(text).group(0)!r}). "
                        "Leave those to Amazon.com.au.")
    return text


def load(path, guide_slugs=()):
    """Read and check picks.csv. Raises PickError naming the row if any rule is broken."""
    path = Path(path)
    if not path.exists():
        return []
    picks, seen = [], set()
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames is None:
            return []
        missing = [c for c in FIELDS if c not in reader.fieldnames]
        if missing:
            raise PickError(f"{path.name}: missing column(s) {missing}; expected {FIELDS}")
        for n, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            try:
                link = (row["amazon_link"] or "").strip()
                asin = check_link(link)
                if asin in seen:
                    raise PickError(f"product {asin} is listed twice")
                seen.add(asin)
                guide = (row["guide"] or "").strip()
                if guide and guide not in guide_slugs:
                    raise PickError(f"guide {guide!r} doesn't exist; use one of {sorted(guide_slugs)} or leave it empty")
                photo = (row.get("photo") or "").strip()
                if photo:
                    f = Path(photo) if Path(photo).is_absolute() else path.parent / photo
                    if not f.is_file() or f.suffix.lower() not in PHOTO_TYPES:
                        raise PickError(f"photo {photo!r} is not a {'/'.join(PHOTO_TYPES)} file that exists")
                    photo = str(f)
                picks.append(Pick(asin, link, check_text("name", row["name"] or "", 90),
                                  check_text("category", row["category"] or "", 40),
                                  check_text("why", row["why"] or "", 220), guide, photo))
            except PickError as e:
                raise PickError(f"{path.name} row {n}: {e}") from None
    return picks
