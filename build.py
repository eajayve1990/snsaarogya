"""Build the Snsaarogya site into docs/: a home page by country, then one folder per country (in/, au/).

Run: F:\\Development\\Projects\\Amazon-FBA\\.venv\\Scripts\\python build.py
Products: the owner edits products.csv, two columns (see products.py). Amazon.in links go on the India pages,
Amazon.com.au links on the Australia pages. autoupdate.py, running in the background, rebuilds, tests and publishes
the site each time it is saved.
Videos: made in snsaarogya-affiliate with  amae.py run <product id> --platform website ; build.py copies the newest.
Preview without touching docs/: set SITE_OUT (an output folder) and PRODUCTS_CSV (a test CSV) in the environment.
"""
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from content import DETAILS, GALLERY_CAPTIONS, GUIDES, UPDATED
from products import STORES, ProductError, load as load_products

# ---- settings -------------------------------------------------------------------------------------------------
SITE_NAME = "Snsaarogya"
BASE_URL = "https://snsaarogya.com/"     # the owner's domain (Cloudflare Registrar), served by Cloudflare (wrangler.jsonc)
HOST = "Cloudflare"
HOST_NOTE = ("Cloudflare may log visitors' IP addresses to run and protect the site, as described in Cloudflare's "
             "privacy policy.")
QA_EAGER = bool(os.environ.get("QA_EAGER"))   # screenshots only: headless capture does not scroll lazy images in
DISCLOSURE = "As an Amazon Associate I earn from qualifying purchases."

HERE = Path(__file__).parent
OUT = Path(os.environ.get("SITE_OUT") or HERE / "docs")
PRODUCTS_CSV = Path(os.environ.get("PRODUCTS_CSV") or HERE / "products.csv")   # the owner edits this in Excel
try:
    PRODUCTS = load_products(PRODUCTS_CSV, DETAILS, HERE / "link-check.json")
except ProductError as err:
    raise SystemExit(f"products.csv problem: {err}") from None
FBA = Path(r"F:\Development\Projects\Amazon-FBA")
SRC = FBA / "data" / "listing_images"
BIG, PED = SRC / "Big_Bowl_Kansa", SRC / "Pedestal_Bowl_Kansa"
VIDEOS = Path(r"F:\Development\Projects\snsaarogya-affiliate\storage\campaigns")   # amae.py run <id> --platform website

LOTUS = ('<path d="M24 37c-5-4-7.5-9-7.5-14S19 13 24 8.5c5 4.5 7.5 9.5 7.5 14.5S29 33 24 37z"/>'
         '<path d="M24 37c-7 0-13-3.5-16.5-10.5 4.5-1.5 9-.5 12.5 2"/>'
         '<path d="M24 37c7 0 13-3.5 16.5-10.5-4.5-1.5-9-.5-12.5 2"/><path d="M10 41h28"/>')


# ---- images ---------------------------------------------------------------------------------------------------
def save_webp(im, name, size=None, q=82):
    if size:
        im = im.copy()
        im.thumbnail((size, size), Image.LANCZOS)
    im.save(OUT / "img" / f"{name}.webp", "WEBP", quality=q, method=6)
    return im.size


def shadowed(cut, pad=60):
    """Cutout with a soft contact shadow under it (site only; never used for Amazon main images)."""
    w, h = cut.size
    canvas = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    sh = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([pad + w * 0.08, pad + h - h * 0.07, pad + w * 0.92, pad + h + h * 0.07],
                               fill=(60, 35, 10, 90))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(18)))
    canvas.alpha_composite(cut, (pad, pad))
    return canvas


def scene(cut, frac, W=1600, H=900, shadow=True):
    """Product centred on a warm radial backdrop (16:9) for guide headers and cards."""
    import numpy as np
    yy, xx = np.mgrid[0:H, 0:W]
    r = np.clip(np.hypot((xx - W * .5) / (W * .62), (yy - H * .42) / (H * .75)), 0, 1)[..., None]
    c0, c1 = np.array([255, 252, 244]), np.array([241, 222, 182])
    bg = Image.fromarray((c0 * (1 - r) + c1 * r).astype("uint8"), "RGB").convert("RGBA")
    cut = cut.crop(cut.getbbox())
    s = min(W * frac / cut.width, H * 0.74 / cut.height)
    cut = cut.resize((round(cut.width * s), round(cut.height * s)), Image.LANCZOS)
    cut = shadowed(cut, 40) if shadow else cut
    bg.alpha_composite(cut, ((W - cut.width) // 2, (H - cut.height) // 2 + 10))
    return bg.convert("RGB")


def build_images():
    (OUT / "img").mkdir(parents=True, exist_ok=True)
    sizes = {}
    big = Image.open(BIG / "src" / "bowl_cutout.png").convert("RGBA")
    ped = Image.open(PED / "src" / "bowl_cutout.png").convert("RGBA")
    # true relative scale: big bowl 12.5 cm wide, pedestal 9 cm wide
    px_cm = ped.width / 9.0
    big = big.resize((round(12.5 * px_cm), round(big.height * 12.5 * px_cm / big.width)), Image.LANCZOS)
    sb, sp = shadowed(big), shadowed(ped)
    W = sb.width + sp.width - 260
    H = max(sb.height, sp.height)
    hero = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hero.alpha_composite(sp, (W - sp.width, 0))
    hero.alpha_composite(sb, (0, H - sb.height))
    hero = hero.crop(hero.getbbox())
    sizes["hero"] = save_webp(hero, "hero", 1400)
    og = Image.new("RGB", (1200, 630), (251, 246, 236))
    t = hero.copy()
    t.thumbnail((1080, 560), Image.LANCZOS)
    og.paste(t, ((1200 - t.width) // 2, (630 - t.height) // 2), t)
    og.save(OUT / "img" / "og.jpg", quality=86)
    for p in PRODUCTS:                                    # card photo, real photo and listing-image gallery
        media = DETAILS.get(p.asin, {})
        if not p.own or "photos" not in media:                        # a new product: no photos until Claude adds its details
            continue
        out_dir, src_dir = (SRC / d for d in media["photos"])
        sizes[f"product-{p['id']}"] = save_webp(shadowed(Image.open(src_dir / "bowl_cutout.png").convert("RGBA")),
                                                f"product-{p['id']}", 900)
        photo = next(src_dir.glob("product_photo.*"))
        files = [("photo", photo)] + [(stem, out_dir / f"{stem}.png") for stem in media["gallery"]]
        for stem, f in files:
            im = Image.open(f).convert("RGB")
            sizes[f"g-{p['id']}-{stem}"] = save_webp(im, f"g-{p['id']}-{stem}", 560, 78)
            sizes[f"g-{p['id']}-{stem}-full"] = save_webp(im, f"g-{p['id']}-{stem}-full", 1600, 80)
    big_r = {v: Image.open(BIG / "src" / f"render_{v}.png").convert("RGBA") for v in ("angle", "top", "high")}
    ped_r = {v: Image.open(PED / "src" / f"render_{v}.png").convert("RGBA") for v in ("angle", "high")}
    scenes = {
        "guide-what-is-kansa": (big, 0.62),             # real photo cutouts and 3D renders of our own bowls
        "guide-kansa-care": (big_r["top"], 0.42, False),
        "guide-kansa-vs": (ped, 0.40),
        "guide-genuine-kansa": (ped_r["high"], 0.42),
        "guide-gift-ideas": (hero, 0.72),
    }
    for name, (cut, frac, *shadow) in scenes.items():
        sizes[name] = save_webp(scene(cut, frac, shadow=shadow[0] if shadow else True), name, None, 80)
    (OUT / "favicon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect width="48" height="48" rx="10" '
        f'fill="#6E1E2B"/><g fill="none" stroke="#E2B65C" stroke-width="2.6" stroke-linecap="round" '
        f'stroke-linejoin="round">{LOTUS}</g></svg>', encoding="utf-8")
    return sizes


def img(name, sizes, alt, cls="", eager=False, root=""):
    w, h = sizes[name]
    load = 'fetchpriority="high"' if eager or QA_EAGER else 'loading="lazy"'
    return (f'<img src="{root}img/{name}.webp" width="{w}" height="{h}" alt="{html.escape(alt)}" {load} decoding="' + ('sync' if QA_EAGER else 'async') + '"'
            + (f' class="{cls}"' if cls else "") + ">")


# ---- page shell -----------------------------------------------------------------------------------------------
COUNT = '<span class="count" data-count hidden></span>'   # filled in by shortlist.js
HOME_PREVIEW = 6                                           # products per country shown on the home page


def stores_used():
    """The stores with at least one product in products.csv, in STORES order: one country page each."""
    return [s for s in STORES if any(p.store == s for p in PRODUCTS)]


def store_products(store):
    return [p for p in PRODUCTS if p.store == store]


def nav_items():
    return ([("index.html", "Home")] + [(f"{s.code}/index.html", s.country) for s in stores_used()]
            + [("guides.html", "Information"), ("about.html", "About"), ("shortlist.html", "Shortlist")])


def url(path):
    """Public address of a page: 'index' -> the site, 'in/index' -> .../in/, 'in/x' -> .../in/x. Cloudflare serves
    in/x.html at in/x (and redirects in/x.html there), so canonical tags and the sitemap use the address without .html."""
    if path == "index":
        return BASE_URL
    return BASE_URL + (path[:-5] if path.endswith("/index") else path)


def hreflang_links():
    """The home page and the country pages are one shop in several countries: tell search engines which is which."""
    links = [f'<link rel="alternate" hreflang="{s.lang}" href="{url(s.code + "/index")}">' for s in stores_used()]
    return "\n".join(links + [f'<link rel="alternate" hreflang="x-default" href="{BASE_URL}">'])


def footer_line():
    names = " and ".join(s.name for s in stores_used())
    if any(not p.own for p in PRODUCTS):
        return f"Our own Kansa tableware and products we've picked, on {names}."
    return f"Snsaarogya's own products, sold on {names}."


def page(path, title, description, body, active="", jsonld=None, noindex=False, lang="en", alternates=False,
         canonical=None, head=""):
    root = BASE_URL if path == "404" else "../" * path.count("/")    # 404.html is served at any depth
    canonical = canonical or url(path)
    full_title = title if path == "index" else f"{title} | {SITE_NAME}"
    nav = "".join(f'<a href="{root}{h}"{" aria-current=\"page\"" if l == active else ""}>{l}'
                  f'{COUNT if l == "Shortlist" else ""}</a>' for h, l in nav_items())
    extra = [head] if head else []
    if noindex:
        extra.append('<meta name="robots" content="noindex">')
    if alternates and len(stores_used()) > 1:
        extra.append(hreflang_links())
    if jsonld:
        extra.append(f'<script type="application/ld+json">{json.dumps(jsonld)}</script>')
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(full_title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{canonical}">
<link rel="icon" href="{root}favicon.svg" type="image/svg+xml">
<meta property="og:type" content="{'article' if path in {g['slug'] for g in GUIDES} else 'website'}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{BASE_URL}img/og.jpg">
<meta name="theme-color" content="#6E1E2B">
<link rel="stylesheet" href="{root}style.css">
<script src="{root}shortlist.js" defer></script>
{chr(10).join(extra)}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <div class="wrap bar">
    <a class="brand" href="{root}index.html" aria-label="{SITE_NAME} home">
      <svg viewBox="0 0 48 48" aria-hidden="true">{LOTUS}</svg><span>{SITE_NAME}</span>
    </a>
    <nav aria-label="Main">{nav}</nav>
  </div>
</header>
<main id="main">
{body}
</main>
<footer class="site-footer">
  <div class="wrap foot">
    <div>
      <a class="brand brand-foot" href="{root}index.html"><svg viewBox="0 0 48 48" aria-hidden="true">{LOTUS}</svg><span>{SITE_NAME}</span></a>
      <p>{footer_line()}</p>
    </div>
    <nav aria-label="Footer">
      <a href="{root}index.html">Our products</a><a href="{root}guides.html">Information</a>
      <a href="{root}about.html">About</a><a href="{root}disclosure.html">Affiliate disclosure &amp; privacy</a>
    </nav>
  </div>
  <div class="wrap fine">
    <p><strong>{DISCLOSURE}</strong> Links to Amazon on this site may be affiliate links. We don't sell anything on
    this site: you buy on Amazon. Amazon and the Amazon logo are trademarks of Amazon.com, Inc. or its affiliates.</p>
    <p>&copy; 2026 {SITE_NAME}. Updated {UPDATED}.</p>
  </div>
</footer>
</body>
</html>
"""


def own_button(asin, label):
    """[[own:ASIN|LABEL]]: a button straight to one of our own products, with exactly its link from products.csv."""
    p = next((p for p in PRODUCTS if p.asin == asin and p.own), None)
    if p is None:                                   # not in products.csv: send readers to the products
        return '<a class="btn btn-amazon" href="index.html">See our products</a>'
    return (f'<a class="btn btn-amazon" href="{html.escape(own_link(p))}" target="_blank" '
            f'rel="{own_rel(p)}">{label} <span aria-hidden="true">&#8599;</span></a>')


def expand_shop(body):
    body = re.sub(r"\[\[own:([^|\]]+)\|([^\]]+)\]\]",
                  lambda m: f'<p class="shop">{own_button(m.group(1), m.group(2))}</p>', body)
    if "[[" in body:
        raise SystemExit(f"unknown button marker in a guide: {body[body.index('[['):][:60]}")
    return body


def words(text):
    return len(re.sub(r"<[^>]+>", " ", text).split())


def guide_card(g, sizes):
    return f"""<a class="card" href="{g['slug']}.html">
  {img(g['image'], sizes, '')}
  <div class="card-body"><span class="kicker">{max(2, round(words(g['body']) / 200))} min read</span>
  <h3>{g['title']}</h3><p>{g['description']}</p></div>
</a>"""


def own_link(p):
    """The owner's affiliate link for a product, exactly as typed in products.csv (checked by products.py)."""
    return p.affiliate_link


def own_rel(p):
    return "sponsored nofollow noopener"


def add_button(key):
    return (f'<button type="button" class="btn btn-ghost btn-sm" data-add="{key}" aria-pressed="false" hidden>'
            'Add to shortlist</button>')


def caption(stem):
    return "Real photo" if stem == "photo" else GALLERY_CAPTIONS[stem.split("_", 1)[1]]


def build_videos():
    """Copy each own product's newest website video, with a poster and captions, into video/. Returns the ids found."""
    (OUT / "video").mkdir(exist_ok=True)
    found = set()
    for p in PRODUCTS:
        if not p.own:
            continue
        mp4s = sorted((VIDEOS / f"{p['id']}-product_intro").glob("v*/website/video.mp4"),
                      key=lambda f: int(f.parents[1].name[1:]))
        if not mp4s:
            print(f"no website video for {p['id']} (in snsaarogya-affiliate: amae.py run {p['id']} --platform website)")
            continue
        d = mp4s[-1].parent
        shutil.copy(d / "video.mp4", OUT / "video" / f"{p['id']}.mp4")
        poster = Image.open(d / "cover.jpg").convert("RGB")
        poster.thumbnail((1280, 1280), Image.LANCZOS)
        poster.save(OUT / "video" / f"{p['id']}.jpg", quality=82)
        srt = (d / "captions.srt").read_text(encoding="utf-8")
        (OUT / "video" / f"{p['id']}.vtt").write_text(
            "WEBVTT\n\n" + re.sub(r"(\d\d:\d\d:\d\d),(\d{3})", r"\1.\2", srt), encoding="utf-8")
        found.add(p["id"])
    return found


def product_card(p, sizes, videos=(), detail=False, root=""):
    """One product. root: the way from the page it sits on back to the site's top folder ("" or "../")."""
    e, pid, store = html.escape, p["id"], p.store.name
    href = f"{root}{p.store.code}/{pid}.html"
    specs = "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in p["specs"])
    has_video = pid in videos and p.own
    label = "Photos and video" if has_video else "More photos" if p.has_details and p.own else "Details"
    more = "" if detail else f' <a href="{href}">{label} &rarr;</a>'
    photo = p.own and f"product-{pid}" in sizes       # only our own photos: Amazon's need the Creators API
    extra = ""
    if detail and has_video:
        extra += f"""<figure class="product-video">
    <video controls preload="none" playsinline poster="{root}video/{pid}.jpg" width="1280" height="720">
      <source src="{root}video/{pid}.mp4" type="video/mp4">
      <track kind="captions" src="{root}video/{pid}.vtt" srclang="en" label="English">
    </video>
    <figcaption>30-second video of the {e(p['name'])}, made from our own photo, with its measured size. No sound.</figcaption>
  </figure>"""
    if detail and photo:
        shots = []
        for s in [s for s in ["photo"] + DETAILS.get(p.asin, {}).get("gallery", []) if f"g-{pid}-{s}" in sizes]:
            thumb = img(f"g-{pid}-{s}", sizes, f"{p['name']}: {caption(s)}", root=root)
            shots.append(f'<figure><a href="{root}img/g-{pid}-{s}-full.webp" target="_blank" rel="noopener">{thumb}</a>'
                         f"<figcaption>{caption(s)}</figcaption></figure>")
        extra += f'<div class="gallery">{"".join(shots)}</div>'
    if p.own:
        note = (f"Sold by us on {store}; price and delivery are shown there. Small variations are natural in "
                "traditional metalwork.")
    else:
        note = f"Sold on {store} by Amazon or a seller there. Check today's price and delivery on {store}."
    image = (f'<div class="product-img">{img(f"product-{pid}", sizes, p["name"] + ", from our own photo", root=root)}'
             '</div>' if photo else "")
    return f"""<article class="product{'' if photo else ' no-img'}" id="{pid}">
  {image}
  <div class="product-body">
    {f'<h1>{e(p.name)}</h1>' if detail else f'<h3><a href="{href}" title="{e(p.name)}">{e(p.name)}</a></h3>'}{f'<p class="tagline">{e(p.tagline)}</p>' if p.tagline else ''}
    {f'<dl class="specs">{specs}</dl>' if specs else ''}
    {f'<p class="uses"><strong>Use it for:</strong> {e(p.uses)}</p>' if p.uses else ''}
    <div class="pick-actions"><a class="btn btn-amazon btn-sm" href="{e(own_link(p))}" target="_blank" rel="{own_rel(p)}">Buy on {store} <span aria-hidden="true">&#8599;</span></a>
      {add_button(p.key)}</div>
    <p class="note">{note}{more}</p>
  </div>
  {extra}
</article>"""


def cards(ps, sizes, videos, root):
    return f'<div class="products">{"".join(product_card(p, sizes, videos, root=root) for p in ps)}</div>'


def home_body(sizes, videos):
    """The home page: one section per country, each with exactly that country's products from products.csv."""
    used = stores_used()
    tiles = ""
    if len(used) > 1:
        tiles = '<nav class="countries" aria-label="Choose your country" data-countries>' + "".join(
            f'<a class="country" data-country="{s.code}" href="{s.code}/index.html"><span class="country-name">'
            f'{s.country}</span><span class="country-store">Buy on {s.name}</span><span class="country-count">'
            f'{len(store_products(s))} product{"" if len(store_products(s)) == 1 else "s"}</span></a>' for s in used) + "</nav>"
    sections = []
    for s in used:
        ps = store_products(s)
        more = (f'<p class="more-link"><a class="btn" href="{s.code}/index.html">See all {len(ps)} products for '
                f'{s.country}</a></p>' if len(ps) > HOME_PREVIEW else "")
        sections.append(f"""<section class="wrap section" id="{s.code}" data-country="{s.code}" aria-labelledby="h-{s.code}">
  <div class="section-head"><h2 id="h-{s.code}">For shoppers in {s.country} <span class="store-tag">{s.name}</span></h2>
  <a href="{s.code}/index.html">All {s.country} products &rarr;</a></div>
  {cards(ps[:HOME_PREVIEW], sizes, videos, "")}{more}
</section>""")
    stores = " and ".join(s.name for s in used)
    return f"""
<section class="wrap section page-head"><p class="eyebrow">Shop on {stores}</p>
<h1>Snsaarogya: shop by country</h1>
<p class="hero-lede">Every button opens the product in your own country's Amazon store, where you see today's price
and delivery and buy.</p>
<p class="aff-note">There is no checkout on this site: you buy on Amazon. {DISCLOSURE}</p>
{tiles}</section>
<div data-countries>{"".join(sections)}</div>"""


def country_body(s, sizes, videos):
    ps = store_products(s)
    others = [o for o in stores_used() if o != s]
    switch = ("<p class=\"country-switch\">Not in " + s.country + "? See products for " + ", ".join(
        f'<a href="../{o.code}/index.html">{o.country}</a>' for o in others) + ".</p>") if others else ""
    if any(p.own for p in ps):
        lede = (f"Our own products, with real photos and measured sizes"
                + (", and products we've picked" if not all(p.own for p in ps) else "")
                + f". Tap <strong>Buy on {s.name}</strong> to see today's price and delivery and to order on Amazon.")
    else:
        lede = (f"Products we've picked for homes in {s.country}. Tap <strong>Buy on {s.name}</strong> to see today's "
                "price and delivery and to order on Amazon.")
    return f"""
<section class="wrap section page-head"><p class="eyebrow">For shoppers in {s.country}</p>
<h1>Snsaarogya on {s.name}</h1>
<p class="hero-lede">{lede}</p>
<p class="aff-note">There is no checkout on this site: you buy on {s.name}. {DISCLOSURE}</p>
{switch}</section>
<section class="wrap section" aria-label="{s.country} products">
  {cards(ps, sizes, videos, "../")}
</section>"""


def shortlist_body():
    data = {p.key: {"name": p.name, "category": f"{p.store.country} \u00b7 {p.store.name}", "link": own_link(p),
                    "store": p.store.name} for p in PRODUCTS}
    return f"""
<section class="wrap section page-head"><p class="eyebrow">Shortlist</p><h1>Your shortlist</h1>
<p class="hero-lede">The products you saved. Open each one on Amazon to see today's price and delivery and to buy it
there.</p>
<p class="aff-note">We don't sell anything on this site and there is no checkout here: you buy on Amazon.
{DISCLOSURE}</p></section>
<section class="wrap section">
  <div id="shortlist" class="shortlist" aria-live="polite">
    <noscript><p>Your shortlist needs JavaScript. You can still open every product from our
    <a href="index.html">home page</a>.</p></noscript>
  </div>
  <p class="note">Your shortlist is saved only in this browser. It isn't sent to us, to Amazon or to anyone else.</p>
</section>
<script type="application/json" id="picks-data">{json.dumps(data).replace("</", "<\\/")}</script>"""


LEGACY = {"kansa-bowl", "kansa-pedestal-bowl", "ashtadhatu-bowl"}   # product pages that lived at the top until 2026-12-13


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    sizes = build_images()
    shutil.copy(HERE / "style.css", OUT / "style.css")
    shutil.copy(HERE / "shortlist.js", OUT / "shortlist.js")
    videos = build_videos()
    used = stores_used()
    third_party = any(not p.own for p in PRODUCTS)
    (OUT / ".nojekyll").write_text("")
    pages = {}

    org = {"@context": "https://schema.org", "@type": "Organization", "name": SITE_NAME, "url": BASE_URL,
           "logo": BASE_URL + "favicon.svg"}
    stores = " and ".join(s.name for s in used)
    pages["index"] = page("index", f"Snsaarogya: Products on {stores}", "Products from Snsaarogya, shown by country: "
        + "; ".join(f"{len(store_products(s))} for {s.country} on {s.name}" for s in used) + ".",
        home_body(sizes, videos), "Home", org, alternates=True)
    for s in used:
        names = [p.name for p in store_products(s)]
        pages[f"{s.code}/index"] = page(f"{s.code}/index", f"Snsaarogya on {s.name}", f"For shoppers in {s.country}: "
            + ", ".join(names[:4]) + (" and more" if len(names) > 4 else "") + f", each linked to {s.name}.",
            country_body(s, sizes, videos), s.country, lang=s.lang, alternates=True)

    cards_html = "".join(guide_card(g, sizes) for g in GUIDES)
    pages["guides"] = page("guides", "Information: Kansa Guides", "Background on Kansa bell metal: what it is, care, "
        "comparisons with brass, copper and steel, spotting genuine Kansa and gift ideas.", f"""
<section class="wrap section page-head"><p class="eyebrow">Information</p><h1>About Kansa</h1>
<p class="hero-lede">Short, practical guides for owners of Kansa tableware. To buy, see
<a href="index.html">our products</a>.</p></section>
<section class="wrap section"><div class="cards">{cards_html}</div></section>
<section class="band">
  <div class="wrap section">
    <h2>Kansa at a glance</h2>
    <div class="facts">
      <div><span class="fact-k">Made of</span><p>Copper and tin, a bronze known as bell metal.</p></div>
      <div><span class="fact-k">Sound</span><p>Rings long and clear when tapped, like a temple bell.</p></div>
      <div><span class="fact-k">Care</span><p>Hand wash, dry at once, polish now and then.</p></div>
      <div><span class="fact-k">Over time</span><p>Darkens naturally; a quick polish brings back the shine.</p></div>
    </div>
  </div>
</section>""", "Information")

    for g in GUIDES:
        others = [o for o in GUIDES if o["slug"] != g["slug"]][:3]
        mins = max(2, round(words(g["body"]) / 200))
        art = {"@context": "https://schema.org", "@type": "Article", "headline": g["title"],
               "description": g["description"], "dateModified": UPDATED, "image": BASE_URL + f"img/{g['image']}.webp",
               "author": {"@type": "Organization", "name": SITE_NAME}, "publisher": {"@type": "Organization", "name": SITE_NAME}}
        pages[g["slug"]] = page(g["slug"], g["title"], g["description"], f"""
<article class="article">
  <div class="wrap narrow">
    <nav class="crumbs" aria-label="Breadcrumb"><a href="index.html">Home</a> / <a href="guides.html">Information</a></nav>
    <h1>{g['title']}</h1>
    <p class="meta">{mins} min read &middot; Updated {UPDATED}</p>
    <p class="aff-note">This page contains links to Amazon. {DISCLOSURE}</p>
    <figure class="article-img">{img(g['image'], sizes, g['title'], eager=True)}</figure>
    <div class="prose">{expand_shop(g['body'])}</div>
  </div>
</article>
<section class="wrap section"><div class="section-head"><h2>Keep reading</h2></div>
<div class="cards">{''.join(guide_card(o, sizes) for o in others)}</div></section>""", "Information", art)

    top_level = set(pages) | {"about", "disclosure", "shortlist", "404"}
    for p in PRODUCTS:                                    # one page per row of products.csv, in its country's folder
        path = f"{p.store.code}/{p.id}"
        if path in pages:
            raise SystemExit(f"product page {path!r} clashes with another page")
        sold = (f"We sell this ourselves on {p.store.name}." if p.own else
                f"We don't sell this ourselves: you buy it on {p.store.name}, from Amazon or a seller there.")
        pages[path] = page(path, p.name, (p.tagline + ". " if p.tagline else "") + f"For shoppers in {p.store.country}: "
            f"{'sold by us' if p.own else 'see it'} on {p.store.name}.", f"""
<section class="wrap section">
  <nav class="crumbs" aria-label="Breadcrumb"><a href="../index.html">Home</a> / <a href="index.html">{p.store.country}</a> / {html.escape(p.name)}</nav>
  <p class="aff-note">{sold} {DISCLOSURE}</p>
  <div class="products products-detail">{product_card(p, sizes, videos, True, "../")}</div>
</section>""", p.store.country, lang=p.store.lang)
    stubs = set()
    for p in PRODUCTS:                                    # old addresses of our own bowls forward to their new pages
        if p.own and p.id in LEGACY and p.store.code == "in":
            if p.id in top_level:
                raise SystemExit(f"product id {p.id!r} clashes with another page name")
            new = f"in/{p.id}"
            pages[p.id] = page(p.id, p.name, f"This page has moved to {url(new)}", f"""
<section class="wrap section page-head"><h1>{html.escape(p.name)}</h1>
<p class="hero-lede">This page has moved: <a href="{new}.html">see the {html.escape(p.name)}</a>.</p></section>""",
                canonical=url(new), head=f'<meta http-equiv="refresh" content="0; url={new}.html">')
            stubs.add(p.id)

    pages["shortlist"] = page("shortlist", "Your Shortlist", "The products you saved from Snsaarogya. Open each one "
        "on Amazon to buy it.", shortlist_body(), "Shortlist", noindex=True)

    picked = (" We also pick a small number of other products for homes in " + " and ".join(s.country for s in used)
              + ", each linked to Amazon in your own country.") if third_party else ""
    pages["about"] = page("about", "About Snsaarogya", "Snsaarogya is a small Indian brand of handmade Kansa "
        "bell-metal tableware." + picked, f"""
<article class="article"><div class="wrap narrow prose">
<p class="eyebrow">About</p><h1>About Snsaarogya</h1>
<p class="lede">Snsaarogya is a small Indian brand of handmade Kansa (bell metal) tableware.{picked}</p>
<p>Kansa is beautiful, but buying it can be confusing: it is easy to mix up with brass, sizes are hard to judge from
photos, and many people are unsure how to care for it. We started this site to answer those questions plainly.</p>
<h2>What we stand for</h2>
<ul>
<li><strong>Real measurements.</strong> Every bowl we sell is listed with its measured size and weight.</li>
<li><strong>No exaggerated claims.</strong> We describe what a product is and how to use it, nothing more.</li>
<li><strong>Your own store.</strong> Every product opens in your own country's Amazon store, so you can buy it.</li>
</ul>
<h2>How we earn</h2>
<p>We sell our own Kansa bowls on Amazon, and the links on this site to Amazon are affiliate links. Read our
<a href="disclosure.html">affiliate disclosure and privacy note</a> for details.</p>
<p><a class="btn" href="index.html">See our products</a></p>
</div></article>""", "About")

    picks_note = ("<p>Most products on this site are made and sold by others. We choose them ourselves; Amazon doesn't "
                  "choose or endorse them. We don't sell them: when you buy one, you buy it from Amazon or a seller "
                  "there, on Amazon's terms.</p>") if third_party else ""
    own_stores = " and ".join(sorted({p.store.name for p in PRODUCTS if p.own})) or "Amazon"
    pages["disclosure"] = page("disclosure", "Affiliate Disclosure and Privacy", "How Snsaarogya earns from links "
        "to Amazon, and what this site does (and does not) collect about visitors.", f"""
<article class="article"><div class="wrap narrow prose">
<p class="eyebrow">Disclosure</p><h1>Affiliate disclosure and privacy</h1>
<h2>Affiliate disclosure</h2>
<p><strong>{DISCLOSURE}</strong></p>
<p>Snsaarogya is a participant in the Amazon Associates Programme ({stores}), an affiliate advertising programme
that lets sites earn advertising fees by linking to Amazon. When you buy through a link marked as going to Amazon, we
may earn a commission at no extra cost to you.</p>
{picks_note}
<p>We also sell our own Snsaarogya bowls on {own_stores}. When you buy one of those, we earn from the sale as the
seller, and the "Buy on" buttons for them are Amazon affiliate links too.</p>
<p>We don't show prices on this site because they change; the current price and delivery date are always shown on
Amazon.</p>
<h2>Privacy</h2>
<ul>
<li>This site sets no cookies and has no ads trackers and no forms. We don't collect personal information.</li>
<li>Cloudflare Web Analytics counts page visits for us. Cloudflare states that it uses no cookies and doesn't identify individual visitors.</li>
<li>Your shortlist is saved in your own browser's local storage. It never leaves your device, and the Clear shortlist
button removes it.</li>
<li>The site is hosted on {HOST}. {HOST_NOTE}</li>
<li>When you follow a link to Amazon, Amazon's own privacy notice and cookies apply on its site.</li>
</ul>
<h2>Trademarks</h2>
<p>Amazon and the Amazon logo are trademarks of Amazon.com, Inc. or its affiliates.</p>
</div></article>""")

    pages["404"] = page("404", "Page not found", "This page could not be found.", f"""
<section class="wrap section page-head"><h1>Page not found</h1>
<p class="hero-lede">That page doesn't exist. See <a href="{BASE_URL}index.html">our products</a> or the
<a href="{BASE_URL}guides.html">information</a> pages.</p></section>""")

    for path, text in pages.items():
        f = OUT / f"{path}.html"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    urls = [url(p) for p in pages if p not in {"404", "shortlist"} | stubs]
    (OUT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{u}</loc><lastmod>{UPDATED}</lastmod></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE_URL}sitemap.xml\n", encoding="utf-8")

    # compliance: the project's unsubstantiated-claims scanner over every page's visible text
    sys.path.insert(0, str(FBA))
    from app.modules.compliance import claims
    texts = {s: re.sub(r"<[^>]+>", " ", t) for s, t in pages.items()}
    findings = claims.scan(texts)
    assert not findings, findings
    coupling_audit([(p.store.code, p.affiliate_link) for p in PRODUCTS])
    internal_links_audit()
    for p in PRODUCTS:
        if not p.has_details:
            print(f"NOTE: {p.name} ({p.store.name}) is new: it shows its name and Buy button only. Ask Claude to add "
                  "a short description.")
    total = sum(words(g["body"]) for g in GUIDES)
    print(f"built {len(pages)} pages, {len(list((OUT / 'img').iterdir()))} images, {total} words of guides, "
          + ", ".join(f"{len(store_products(s))} {s.name} products" for s in used) + f"; claims scan clean -> {OUT}")


# a link whose HOST is Amazon's (www.amazon.in, m.media-amazon.com, amzn.to, link.amazon, a.co ...); our own page
# addresses may contain the word in the path (snsaarogya.com/in/amazon-brand-presto-...), which is not an Amazon link
AMAZON_URL = re.compile(r"https?://(?:[\w-]+\.)*(?:[\w-]*(?:amazon|amzn|amzlinks)[\w-]*\.[a-z]{2,}(?:\.[a-z]{2})?"
                        r"|a\.co|link\.amazon)(?![\w.-])[^\s\"'<>]*", re.I)


def coupling_audit(links):
    """Every Amazon link on every page must be exactly one of the owner's links in products.csv, and a country's
    pages (in/, au/) may only link to that country's store. links: (store code, link) pairs."""
    by_code = {}
    for code, link in links:
        by_code.setdefault(code, set()).add(link)
    everything = set().union(*by_code.values()) if by_code else set()
    codes, bad = {s.code for s in STORES}, []
    for f in sorted(OUT.rglob("*.html")):
        rel = f.relative_to(OUT).as_posix()
        folder = rel.split("/")[0] if "/" in rel else ""
        allowed = by_code.get(folder, set()) if folder in codes else everything
        for u in AMAZON_URL.findall(f.read_text(encoding="utf-8")):
            if html.unescape(u) not in allowed:
                bad.append(f"{rel}: {u}")
    if bad:
        raise SystemExit("Amazon links that are not in products.csv, or on the wrong country's page:\n" + "\n".join(bad))


def internal_links_audit():
    """Every link to another page or file of this site must lead to a file that was built, inside the site."""
    top, bad = OUT.resolve(), []
    for f in sorted(OUT.rglob("*.html")):
        rel = f.relative_to(OUT).as_posix()
        for href in re.findall(r'(?:href|src)="([^"#:]+)(?:#[^"]*)?"', f.read_text(encoding="utf-8")):
            target = (f.parent / href).resolve()
            if not target.is_file() or top not in target.parents:
                bad.append(f"{rel}: {href}")
    if bad:
        raise SystemExit("links to pages that don't exist:\n" + "\n".join(sorted(set(bad))))


if __name__ == "__main__":
    main()
