"""products.csv: the owner's products on Amazon.in and Amazon.com.au. The owner fills two columns only: name, affiliate_link.

Everything else is worked out here, and the button is tied to exactly what the owner typed:
- Each link is checked. A short link (amzn.to, amzn.asia, and link.amazon / amzlinks.in, which SiteStripe's
  "Short link" now gives on Amazon.in) is followed through its redirects, reading only the redirect answers (kept in
  link-check.json, so each link is checked once); a full link is read directly. It must end on a product page of
  Amazon.in or Amazon.com.au carrying the owner's tag for THAT store (snsaarogya-21 / snsaarogya-22), otherwise the
  row is refused.
- The store decides the country: an Amazon.in product goes on the India pages (/in/), an Amazon.com.au product on the
  Australia pages (/au/). A shopper can only buy from their own country's Amazon store.
- Names may be Amazon's own title, up to NAME_LIMIT characters (Amazon's usual title limit); cards show the first
  lines and the product page shows it whole.
- The product code (ASIN) comes from where the link ends. Descriptions, sizes, photos and video come from
  content.DETAILS[asin], which Claude maintains. A new product shows its name and Buy button until details are added.
- The name must fit the product the link opens (content.DETAILS name words), so a swapped name and link is refused.
- The Buy button uses the link exactly as typed. build.py refuses any page with an Amazon link not in products.csv,
  and any country page with a link to another country's store.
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



@dataclass(frozen=True)
class Store:
    code: str          # the site folder: /in/, /au/
    host: str
    tag: str           # the owner's Amazon Associates store ID for this marketplace
    name: str          # shown on buttons: "Buy on Amazon.in"
    country: str
    lang: str


STORES = [Store("in", "www.amazon.in", "snsaarogya-21", "Amazon.in", "India", "en-IN"),
          Store("au", "www.amazon.com.au", "snsaarogya-22", "Amazon.com.au", "Australia", "en-AU")]
BY_HOST = {s.host: s for s in STORES}
SHORT_HOSTS = {"amzn.to", "amzn.asia"}
APP_HOSTS = {"link.amazon", "amzlinks.in", "a.co"}  # Amazon's newer short links (SiteStripe on .in, app share)
REDIRECT_HOSTS = SHORT_HOSTS | APP_HOSTS
NAME_LIMIT = 200
COLUMNS = ["name", "affiliate_link"]
# prices, ratings and deal language: only Amazon's own data feed (Creators API) may supply these
FORBIDDEN = re.compile(
    r"(?:A?\$|₹|\b(?:AUD|USD|INR|Rs\.?))\s?\d"
    r"|\d(?:\.\d)?\s*(?:/\s*5\s*)?(?:stars?|★)"
    r"|\d+\s*%\s*off|\b(?:reviews?|ratings?)\b\s*:?\s*\d|\d[\d,]*\s+(?:reviews|ratings)\b"
    r"|\b(?:cheapest|lowest price|best price|on sale|best\s?seller)\b|#\s?1\b", re.I)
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
    store: Store
    tagline: str = ""
    uses: str = ""
    specs: list = field(default_factory=list)
    has_details: bool = False
    own: bool = False                               # one of Snsaarogya's own products (we are the seller)

    @property
    def key(self):                                  # shortlist key: the same ASIN can be sold in two stores
        return f"{self.store.code}:{self.asin}"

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


def final_target(link, cache, hops=4):
    """Follow Amazon's short links (amzn.to; link.amazon -> amzlinks.in -> ...) to the address they finally open."""
    for _ in range(hops):
        if urlsplit(link).netloc.lower() not in REDIRECT_HOSTS:
            break
        link = cache.target(link)
    return link


def check_link(link, cache):
    """Return (ASIN, store) for the product the link opens. Refuse anything that isn't the owner's affiliate link."""
    u = urlsplit(link)
    host = u.netloc.lower()
    if u.scheme != "https" or not host:
        raise ProductError(f"affiliate_link {link!r} should start with https://")
    if host in REDIRECT_HOSTS:
        if len(u.path) < 2:
            raise ProductError(f"affiliate_link {link!r} is missing the part after {host}/")
        target = final_target(link, cache)
    elif host in BY_HOST:
        target = link
    else:
        raise ProductError("affiliate_link must be your SiteStripe link (amzn.to/..., link.amazon/... or the full www.amazon.in or "
                           f"www.amazon.com.au link), not {host}")
    t = urlsplit(target)
    store = BY_HOST.get(t.netloc.lower())
    if store is None:
        raise ProductError(f"{link} opens {t.netloc or target}, not Amazon.in or Amazon.com.au")
    m = ASIN_PATH.match(t.path)
    if not m:
        raise ProductError(f"{link} doesn't open a product page")
    tags = parse_qs(t.query).get("tag", [])
    if tags != [store.tag]:
        other = next((s for s in STORES if [s.tag] == tags), None)
        hint = (f" ({other.tag} is your {other.name} tag; for {store.name}, copy the link from SiteStripe while signed "
                f"in to {store.name} Associates)") if other else ". Copy it from SiteStripe"
        raise ProductError(f"{link} isn't your {store.name} affiliate link: it carries "
                           f"{'tag ' + ', '.join(tags) if tags else 'no tag'}, not {store.tag}{hint}")
    return m.group(1), store


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60].strip("-")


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
    out, seen, ids = [], {}, {s.code: set() for s in STORES}
    for n, row in enumerate(rows, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in row.items() if k}
        if not (row.get("name") or row.get("affiliate_link")):
            continue                                # blank line
        try:
            name = text("name", row.get("name", ""), NAME_LIMIT)
            link = row.get("affiliate_link", "")
            if not link:
                raise ProductError("affiliate_link is empty")
            asin, store = check_link(link, cache)
            if (store.code, asin) in seen:
                raise ProductError(f"this link opens the same product as row {seen[store.code, asin]}")
            check_name(name, asin, details)
        except ProductError as e:
            raise ProductError(f"{path.name} row {n}: {e}") from None
        seen[store.code, asin] = n
        d = details.get(asin, {})
        pid = d.get("id") or slug(name) or asin.lower()
        if pid in ids[store.code]:                  # two products with the same name in one store
            pid = f"{pid}-{asin.lower()}"
        ids[store.code].add(pid)
        out.append(Product(pid, name, link, asin, store, d.get("tagline", ""), d.get("uses", ""),
                           list(d.get("specs", [])), bool(d), bool(d.get("own"))))
    if not out:
        raise ProductError(f"{path.name} has no products")
    return out
