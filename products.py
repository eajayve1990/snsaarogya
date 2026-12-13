"""products.csv: the owner's own products on Amazon.in. The owner fills two columns only: name, affiliate_link.

Everything else is worked out here, and the button is tied to exactly what the owner typed:
- Each link is checked. An amzn.to short link is opened one redirect deep (the answer is kept in link-check.json, so
  each link is checked once); a full www.amazon.in link is read directly. It must end on an Amazon.in product page
  carrying the owner's tag, otherwise the row is refused.
- link.amazon / amzlinks.in links are refused. On phones they hand the visitor to the Amazon app (on Android through an
  intent:// URL), which can land in the wrong store when the app is set to another country. SiteStripe's
  "Short link" (amzn.to) or "Full link" go straight to the product page.
- The product code (ASIN) comes from where the link ends. Descriptions, sizes, photos and video come from
  content.DETAILS[asin], which Claude maintains. A new product shows its name and Buy button until details are added.
- The name must fit the product the link opens (content.DETAILS name words), so a swapped name and link is refused.
- The Buy button uses the link exactly as typed. build.py refuses any page with an Amazon link not in products.csv.
"""
import csv
import io
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from picks import FORBIDDEN

STORE_HOST = "www.amazon.in"
TAG = "snsaarogya-21"
SHORT_HOST = "amzn.to"
APP_HOSTS = {"link.amazon", "amzlinks.in", "a.co"}  # app-share links: they divert phones to the Amazon app
COLUMNS = ["name", "affiliate_link"]
ASIN_PATH = re.compile(r"^/(?:[^/]+/)?(?:dp|gp/product)/([A-Z0-9]{10})(?:[/?]|$)")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"


class ProductError(ValueError):
    pass


@dataclass
class Product:
    id: str
    name: str
    affiliate_link: str                             # exactly as the owner typed it
    asin: str
    tagline: str = ""
    uses: str = ""
    specs: list = field(default_factory=list)
    has_details: bool = False

    def __getitem__(self, key):                     # build.py reads products as p["name"]
        return getattr(self, key)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None                                 # stop at the first hop: a 3xx then raises HTTPError


def resolve_online(link):
    """Where an amzn.to link points: its first redirect (only the Location header is read; no Amazon page is fetched)."""
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        opener.open(urllib.request.Request(link, headers={"User-Agent": UA}), timeout=20)
    except urllib.error.HTTPError as e:
        if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
            return e.headers["Location"]
        raise ProductError(f"{link} answered HTTP {e.code}; check the link in Amazon Associates") from None
    except (urllib.error.URLError, TimeoutError) as e:
        raise ProductError(f"couldn't check {link} (no internet?): {e}. Save the file again to retry.") from None
    raise ProductError(f"{link} doesn't lead anywhere; check the link in Amazon Associates")


class LinkCache:
    """link-check.json: short link -> where it points. A short link's target never changes, so one check is enough."""

    def __init__(self, path, resolve=resolve_online):
        self.path, self.resolve = Path(path) if path else None, resolve
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path and self.path.exists() else {}

    def target(self, link):
        if link not in self.data:
            self.data[link] = self.resolve(link)
            if self.path:
                self.path.write_text(json.dumps(self.data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        return self.data[link]


def check_link(link, cache):
    """Return the ASIN the link opens. Refuse anything that isn't the owner's affiliate link to an Amazon.in product."""
    u = urlsplit(link)
    host = u.netloc.lower()
    if u.scheme != "https" or not host:
        raise ProductError(f"affiliate_link {link!r} should start with https://")
    if host in APP_HOSTS:
        raise ProductError(f"{host} links send phone visitors into the Amazon app, which can open the wrong store. "
                           "In Amazon.in SiteStripe, copy the 'Short link' (amzn.to/...) or 'Full link' instead")
    if host == SHORT_HOST:
        if len(u.path) < 2:
            raise ProductError(f"affiliate_link {link!r} is missing the part after amzn.to/")
        target = cache.target(link)
    elif host == STORE_HOST:
        target = link
    else:
        raise ProductError(f"affiliate_link must be your Amazon.in link (amzn.to/... or {STORE_HOST}/dp/...), "
                           f"not {host}")
    t = urlsplit(target)
    if t.netloc.lower() != STORE_HOST:
        raise ProductError(f"{link} opens {t.netloc or target}, not Amazon.in")
    m = ASIN_PATH.match(t.path)
    if not m:
        raise ProductError(f"{link} doesn't open a product page")
    tags = parse_qs(t.query).get("tag", [])
    if tags != [TAG]:
        raise ProductError(f"{link} isn't your affiliate link: it carries "
                           f"{'tag ' + ', '.join(tags) if tags else 'no tag'}, not {TAG}. Copy it from SiteStripe")
    return m.group(1)


def words(text):
    return set(re.findall(r"[a-z]+", text.lower()))


def check_name(name, asin, details):
    """For a product we know, the name must mention its own words and none that belong only to another product."""
    if asin not in details:
        return
    vocab = set().union(*(set(d.get("must", [])) | set(d.get("may", [])) for d in details.values()))
    mine = details[asin]
    allowed = set(mine.get("must", [])) | set(mine.get("may", []))
    used = words(name) & vocab
    wrong, missing = used - allowed, set(mine.get("must", [])) - used
    if wrong or missing:
        raise ProductError(f"the name {name!r} doesn't fit the link: the link opens "
                           f"{mine.get('title', asin)}. Check that the name and link are on the same row")


def text(col, value, limit):
    value = " ".join(value.split())
    if not value:
        raise ProductError(f"{col} is empty")
    if len(value) > limit:
        raise ProductError(f"{col} is {len(value)} characters; keep it under {limit}")
    hit = FORBIDDEN.search(value)
    if hit:
        raise ProductError(f"{col} mentions a price, rating, review or deal ({hit.group(0)!r}). "
                           "Amazon's rules say to leave those to Amazon.")
    return value


def read_rows(path):
    raw = Path(path).read_bytes()
    try:
        data = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        data = raw.decode("cp1252")                 # Excel's plain "CSV (Comma delimited)" format
    return list(csv.DictReader(io.StringIO(data)))


def load(path, details=None, cache_path=None, resolve=resolve_online):
    """Read products.csv. Returns the products in file order. Errors name the row as Excel numbers it."""
    path, details = Path(path), details or {}
    if not path.exists():
        raise ProductError(f"{path} not found")
    rows = read_rows(path)
    header = [(h or "").strip().lower() for h in (rows[0].keys() if rows else [])]
    if any(c not in header for c in COLUMNS):
        raise ProductError(f"{path.name}: the first row must be the headings name,affiliate_link")
    cache = LinkCache(cache_path, resolve)
    out, seen = [], {}
    for n, row in enumerate(rows, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if not (row.get("name") or row.get("affiliate_link")):
            continue                                # blank line
        try:
            name = text("name", row.get("name", ""), 90)
            link = row.get("affiliate_link", "")
            if not link:
                raise ProductError("affiliate_link is empty")
            asin = check_link(link, cache)
            if asin in seen:
                raise ProductError(f"this link opens the same product as row {seen[asin]}")
            check_name(name, asin, details)
        except ProductError as e:
            raise ProductError(f"{path.name} row {n}: {e}") from None
        seen[asin] = n
        d = details.get(asin, {})
        out.append(Product(d.get("id") or asin.lower(), name, link, asin, d.get("tagline", ""), d.get("uses", ""),
                           list(d.get("specs", [])), bool(d)))
    if not out:
        raise ProductError(f"{path.name} has no products")
    return out
