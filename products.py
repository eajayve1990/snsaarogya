"""products.csv: the owner's own Snsaarogya products, kept in Excel. Save the file and autoupdate.py publishes it.

One row per product. Columns (keep the header row as it is):
  id                 short code that links a row to its photos and video. Leave blank for a new product: it is made
                     from the name. Don't change it for an existing product.
  show               yes or no (blank means yes). "no" hides the product without deleting the row.
  name, affiliate_link, asin, short_description, use_it_for: required.
  material, top_diameter, height, base, weight, finish, care: optional; blank ones are left off the page.
  photo              optional, for a new product: an image file in the photos folder next to this file
                     (or a full path). Existing products already have their photo sets.

affiliate_link: the owner's Amazon.in SiteStripe link (amzn.to or link.amazon short link, or a full
www.amazon.in/dp/... link). A full link with no tag gets the owner's tag added; a different tag is refused.
asin: the 10-character code after /dp/ on the Amazon page. It can be blank for a full /dp/ link.
Text must not mention prices, ratings, reviews or deals (Amazon Associates rule) and must pass the build's claims scan.
"""
import csv
import io
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from picks import FORBIDDEN

STORE_HOST = "www.amazon.in"
TAG = "snsaarogya-21"
SHORT_HOSTS = {"amzn.to", "link.amazon"}        # Amazon's own short-link domains (.amazon is Amazon's TLD)
REQUIRED = ["id", "show", "name", "affiliate_link", "asin", "short_description", "use_it_for"]
SPECS = [("material", "Material"), ("top_diameter", "Top diameter"), ("height", "Height"), ("base", "Base"),
         ("weight", "Weight"), ("finish", "Finish"), ("care", "Care")]
FIELDS = REQUIRED + [c for c, _ in SPECS] + ["photo"]
LIMITS = {"name": 90, "short_description": 120, "use_it_for": 300}
ASIN = re.compile(r"^[A-Z0-9]{10}$")
ASIN_PATH = re.compile(r"^/(?:[^/]+/)?(?:dp|gp/product)/([A-Z0-9]{10})(?:[/?]|$)")
PHOTO_TYPES = (".jpg", ".jpeg", ".png", ".webp")


class ProductError(ValueError):
    pass


@dataclass
class Product:
    id: str
    name: str
    affiliate_link: str
    asin: str
    tagline: str
    uses: str
    specs: list = field(default_factory=list)
    photo: str = ""                                 # resolved path, only for products without a photo set

    def __getitem__(self, key):                     # build.py reads products as p["name"], p.get("affiliate_link")
        return getattr(self, key)

    def get(self, key, default=None):
        return getattr(self, key, default)


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].strip("-")


def text(col, value, limit):
    value = " ".join(value.split())
    if len(value) > limit:
        raise ProductError(f"{col} is {len(value)} characters; keep it under {limit}")
    hit = FORBIDDEN.search(value)
    if hit:
        raise ProductError(f"{col} mentions a price, rating, review or deal ({hit.group(0)!r}). "
                           "Amazon's rules say to leave those to Amazon.")
    return value


def check_link(link, asin):
    """Return (link, asin). Short links are kept as given; full amazon.in product links get the owner's tag."""
    link = link.strip()
    u = urlsplit(link)
    host = u.netloc.lower()
    if u.scheme not in ("https", "http") or not host:
        raise ProductError(f"affiliate_link {link!r} is not a web link (it should start with https://)")
    if host in SHORT_HOSTS:
        if len(u.path) < 2:
            raise ProductError(f"affiliate_link {link!r} is missing the part after {host}/")
        if not asin:
            raise ProductError("asin is empty. A short link hides the product code, so copy it from the Amazon page "
                               "(the 10 characters after /dp/)")
        return u._replace(scheme="https", netloc=host).geturl(), asin
    if host in ("amazon.in", STORE_HOST):
        m = ASIN_PATH.match(u.path)
        if not m:
            raise ProductError(f"affiliate_link {link!r} is not an Amazon.in product page (it needs /dp/ and the code)")
        if asin and asin != m.group(1):
            raise ProductError(f"asin {asin} doesn't match the product code {m.group(1)} in affiliate_link")
        tags = parse_qs(u.query).get("tag", [])
        if tags and tags != [TAG]:
            raise ProductError(f"affiliate_link carries tag {', '.join(tags)}, not your Amazon.in tag {TAG}")
        query = u.query if tags else (u.query + "&" if u.query else "") + f"tag={TAG}"
        return f"https://{STORE_HOST}{u.path}?{query}", m.group(1)
    raise ProductError(f"affiliate_link must be an Amazon.in link (amzn.to, link.amazon or {STORE_HOST}), "
                       f"not {host}")


def read_rows(path):
    raw = Path(path).read_bytes()
    try:
        data = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        data = raw.decode("cp1252")                 # Excel's plain "CSV (Comma delimited)" format
    return list(csv.DictReader(io.StringIO(data)))


def load(path, media=None):
    """Read products.csv. Returns the products to show, in file order. Errors name the row (as Excel numbers it)."""
    path, media = Path(path), media or {}
    if not path.exists():
        raise ProductError(f"{path} not found")
    rows = read_rows(path)
    header = [h.strip().lower() for h in (rows[0].keys() if rows else [])]
    missing = [c for c in REQUIRED if c not in header]
    if missing:
        raise ProductError(f"{path.name}: the header row is missing {', '.join(missing)}. Keep the first row as it was.")
    out, ids, asins = [], set(), set()
    for n, row in enumerate(rows, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if not any(row.values()):
            continue                                # blank line
        try:
            show = row.get("show", "").lower()
            if show not in ("", "yes", "y", "true", "1", "no", "n", "false", "0"):
                raise ProductError(f"show is {row['show']!r}; use yes or no")
            for col in ("name", "affiliate_link", "short_description", "use_it_for"):
                if not row.get(col):
                    raise ProductError(f"{col} is empty")
            pid = slug(row.get("id") or row["name"])
            asin = row.get("asin", "").upper().replace(" ", "")
            if asin and not ASIN.match(asin):
                raise ProductError(f"asin {row['asin']!r} should be 10 letters and digits, like B0HVCF3W8T")
            link, asin = check_link(row["affiliate_link"], asin)
            if pid in ids:
                raise ProductError(f"id {pid!r} is used by an earlier row")
            if asin in asins:
                raise ProductError(f"asin {asin} is used by an earlier row")
            ids.add(pid)
            asins.add(asin)
            p = Product(pid, text("name", row["name"], LIMITS["name"]), link, asin,
                        text("short_description", row["short_description"], LIMITS["short_description"]),
                        text("use_it_for", row["use_it_for"], LIMITS["use_it_for"]),
                        [(label, text(col, row[col], 80)) for col, label in SPECS if row.get(col)])
            if row.get("photo") and pid not in media:
                photo = Path(row["photo"].strip('"'))
                photo = photo if photo.is_absolute() else path.parent / "photos" / photo
                if photo.suffix.lower() not in PHOTO_TYPES or not photo.is_file():
                    raise ProductError(f"photo {row['photo']!r} not found (put it in the photos folder next to "
                                       f"{path.name}; jpg, png or webp)")
                p.photo = str(photo)
        except ProductError as e:
            raise ProductError(f"{path.name} row {n}: {e}") from None
        if show in ("no", "n", "false", "0"):
            continue
        out.append(p)
    if not out:
        raise ProductError(f"{path.name} has no products to show")
    return out
