"""Build the Snsaarogya guide site into docs/ (served by GitHub Pages).

Run: F:\\Development\\Projects\\Amazon-FBA\\.venv\\Scripts\\python build.py
Our products: the owner edits products.csv (see products.py). autoupdate.py, running in the background, rebuilds,
tests and publishes the site each time it is saved.
Picks: add amazon.com.au products to picks.csv (see picks.py), rebuild, then run deploy.py.
Videos: made in snsaarogya-affiliate with  amae.py run <product id> --platform website ; build.py copies the newest.
Preview without touching docs/: set SITE_OUT (an output folder) and PICKS_CSV (a test CSV) in the environment.
"""
import html
import json
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote_plus

from PIL import Image, ImageDraw, ImageFilter

from content import GALLERY_CAPTIONS, GUIDES, MEDIA, UPDATED
from products import ProductError, load as load_products
from picks import STORE_HOST, PickError, load as load_picks

# ---- settings -------------------------------------------------------------------------------------------------
SITE_NAME = "Snsaarogya"
BASE_URL = "https://eajayve1990.github.io/snsaarogya/"
AMAZON = "www.amazon.in"          # store for our own bowls and the guides' search buttons
ASSOCIATE_TAG = "snsaarogya-21"   # amazon.in tracking ID, read from the owner's own SiteStripe short links (2026-12-13).
                                  # snsaarogya-22 is the amazon.com.au one (picks.csv only).
QA_EAGER = bool(os.environ.get("QA_EAGER"))   # screenshots only: headless capture does not scroll lazy images in
DISCLOSURE = "As an Amazon Associate I earn from qualifying purchases."

HERE = Path(__file__).parent
OUT = Path(os.environ.get("SITE_OUT") or HERE / "docs")
PICKS_CSV = Path(os.environ.get("PICKS_CSV") or HERE / "picks.csv")
PRODUCTS_CSV = Path(os.environ.get("PRODUCTS_CSV") or HERE / "products.csv")   # the owner edits this in Excel
try:
    PRODUCTS = load_products(PRODUCTS_CSV, MEDIA)
except ProductError as err:
    raise SystemExit(f"products.csv problem: {err}") from None
STORE = "Amazon.com.au"
FBA = Path(r"F:\Development\Projects\Amazon-FBA")
SRC = FBA / "data" / "listing_images"
BIG, PED = SRC / "Big_Bowl_Kansa", SRC / "Pedestal_Bowl_Kansa"
VIDEOS = Path(r"F:\Development\Projects\snsaarogya-affiliate\storage\campaigns")   # amae.py run <id> --platform website
OWN_STORE = "Amazon.in"

LOTUS = ('<path d="M24 37c-5-4-7.5-9-7.5-14S19 13 24 8.5c5 4.5 7.5 9.5 7.5 14.5S29 33 24 37z"/>'
         '<path d="M24 37c-7 0-13-3.5-16.5-10.5 4.5-1.5 9-.5 12.5 2"/>'
         '<path d="M24 37c7 0 13-3.5 16.5-10.5-4.5-1.5-9-.5-12.5 2"/><path d="M10 41h28"/>')


def amazon_link(query="", asin=""):
    url = f"https://{AMAZON}/dp/{asin}" if asin else f"https://{AMAZON}/s?k={quote_plus(query)}"
    if ASSOCIATE_TAG:
        url += ("&" if "?" in url else "?") + f"tag={ASSOCIATE_TAG}"
    return url


def shop_button(query, label, cls="btn btn-amazon"):
    return (f'<a class="{cls}" href="{html.escape(amazon_link(query))}" target="_blank" '
            f'rel="sponsored nofollow noopener">{label} <span aria-hidden="true">&#8599;</span></a>')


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
        if p.id not in MEDIA:                             # a new product: its one photo from products.csv
            if p.photo:
                im = Image.open(p.photo).convert("RGB")
                sizes[f"product-{p.id}"] = save_webp(im, f"product-{p.id}", 900)
                sizes[f"g-{p.id}-photo"] = save_webp(im, f"g-{p.id}-photo", 560, 78)
                sizes[f"g-{p.id}-photo-full"] = save_webp(im, f"g-{p.id}-photo-full", 1600, 80)
            continue
        out_dir, src_dir = (SRC / d for d in MEDIA[p.id]["photos"])
        sizes[f"product-{p['id']}"] = save_webp(shadowed(Image.open(src_dir / "bowl_cutout.png").convert("RGBA")),
                                                f"product-{p['id']}", 900)
        photo = next(src_dir.glob("product_photo.*"))
        files = [("photo", photo)] + [(stem, out_dir / f"{stem}.png") for stem in MEDIA[p.id]["gallery"]]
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


def img(name, sizes, alt, cls="", eager=False):
    w, h = sizes[name]
    load = 'fetchpriority="high"' if eager or QA_EAGER else 'loading="lazy"'
    return (f'<img src="img/{name}.webp" width="{w}" height="{h}" alt="{html.escape(alt)}" {load} decoding="' + ('sync' if QA_EAGER else 'async') + '"'
            + (f' class="{cls}"' if cls else "") + ">")


# ---- page shell -----------------------------------------------------------------------------------------------
NAV = [("index.html", "Home"), ("guides.html", "Guides"), ("shop.html", "Shop"), ("our-kansa.html", "Our Bowls"),
       ("about.html", "About"), ("shortlist.html", "Shortlist")]
COUNT = '<span class="count" data-count hidden></span>'   # filled in by shortlist.js


def page(slug, title, description, body, active="", jsonld=None, noindex=False):
    canonical = BASE_URL + ("" if slug == "index" else f"{slug}.html")
    full_title = title if slug == "index" else f"{title} | {SITE_NAME}"
    nav = "".join(f'<a href="{h}"{" aria-current=\"page\"" if l == active else ""}>{l}{COUNT if l == "Shortlist" else ""}</a>'
                  for h, l in NAV)
    ld = f'<script type="application/ld+json">{json.dumps(jsonld)}</script>' if jsonld else ""
    if noindex:
        ld = '<meta name="robots" content="noindex">\n' + ld
    return f"""<!doctype html>
<html lang="en-IN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(full_title)}</title>
<meta name="description" content="{html.escape(description)}">
<link rel="canonical" href="{canonical}">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<meta property="og:type" content="{'article' if slug in {g['slug'] for g in GUIDES} else 'website'}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{html.escape(title)}">
<meta property="og:description" content="{html.escape(description)}">
<meta property="og:url" content="{canonical}">
<meta property="og:image" content="{BASE_URL}img/og.jpg">
<meta name="theme-color" content="#6E1E2B">
<link rel="stylesheet" href="style.css">
<script src="shortlist.js" defer></script>
{ld}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <div class="wrap bar">
    <a class="brand" href="index.html" aria-label="{SITE_NAME} home">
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
      <a class="brand brand-foot" href="index.html"><svg viewBox="0 0 48 48" aria-hidden="true">{LOTUS}</svg><span>{SITE_NAME}</span></a>
      <p>Plain, honest guides to Kansa bell metal and traditional Indian tableware.</p>
    </div>
    <nav aria-label="Footer">
      <a href="guides.html">All guides</a><a href="shop.html">Shop</a><a href="our-kansa.html">Our bowls</a>
      <a href="about.html">About</a><a href="disclosure.html">Affiliate disclosure &amp; privacy</a>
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


def own_button(pid, label):
    """[[own:PRODUCT_ID|LABEL]]: a button straight to one of our own bowls, through the owner's affiliate link."""
    p = next((p for p in PRODUCTS if p.id == pid), None)
    if p is None:                                   # hidden or removed in products.csv: send readers to the Shop
        return '<a class="btn btn-amazon" href="shop.html">See our bowls in the Shop</a>'
    return (f'<a class="btn btn-amazon" href="{html.escape(own_link(p))}" target="_blank" '
            f'rel="{own_rel(p)}">{label} <span aria-hidden="true">&#8599;</span></a>')


def expand_shop(body):
    body = re.sub(r"\[\[own:([^|\]]+)\|([^\]]+)\]\]",
                  lambda m: f'<p class="shop">{own_button(m.group(1), m.group(2))}</p>', body)
    return re.sub(r"\[\[shop:([^|\]]+)\|([^\]]+)\]\]",
                  lambda m: f'<p class="shop">{shop_button(m.group(1), m.group(2))}</p>', body)


def words(text):
    return len(re.sub(r"<[^>]+>", " ", text).split())


def guide_card(g, sizes):
    return f"""<a class="card" href="{g['slug']}.html">
  {img(g['image'], sizes, '')}
  <div class="card-body"><span class="kicker">{max(2, round(words(g['body']) / 200))} min read</span>
  <h3>{g['title']}</h3><p>{g['description']}</p></div>
</a>"""




def own_link(p):
    """The owner's Amazon.in affiliate link for one of our bowls, as checked by products.py."""
    return p.affiliate_link


def own_rel(p):
    return "sponsored nofollow noopener"


def add_button(asin):
    return (f'<button type="button" class="btn btn-ghost btn-sm" data-add="{asin}" aria-pressed="false" hidden>'
            'Add to shortlist</button>')


def caption(stem):
    return "Real photo" if stem == "photo" else GALLERY_CAPTIONS[stem.split("_", 1)[1]]


def build_videos():
    """Copy each product's newest website video, with a poster and captions, into video/. Returns the ids found."""
    (OUT / "video").mkdir(exist_ok=True)
    found = set()
    for p in PRODUCTS:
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


def product_card(p, sizes, videos=(), detail=False):
    e, pid = html.escape, p["id"]
    specs = "".join(f"<div><dt>{e(k)}</dt><dd>{e(v)}</dd></div>" for k, v in p["specs"])
    has_video = pid in videos
    more = "" if detail else f' <a href="our-kansa.html#{pid}">Photos{" and video" if has_video else ""} &rarr;</a>'
    extra = ""
    if detail and has_video:
        extra += f"""<figure class="product-video">
    <video controls preload="none" playsinline poster="video/{pid}.jpg" width="1280" height="720">
      <source src="video/{pid}.mp4" type="video/mp4">
      <track kind="captions" src="video/{pid}.vtt" srclang="en" label="English">
    </video>
    <figcaption>30-second video of the {e(p['name'])}, made from our own photo, with its measured size. No sound.</figcaption>
  </figure>"""
    if detail:
        shots = []
        for s in [s for s in ["photo"] + MEDIA.get(pid, {}).get("gallery", []) if f"g-{pid}-{s}" in sizes]:
            thumb = img(f"g-{pid}-{s}", sizes, f"{p['name']}: {caption(s)}")
            shots.append(f'<figure><a href="img/g-{pid}-{s}-full.webp" target="_blank" rel="noopener">{thumb}</a>'
                         f"<figcaption>{caption(s)}</figcaption></figure>")
        extra += f'<div class="gallery">{"".join(shots)}</div>'
    return f"""<article class="product" id="{pid}">
  <div class="product-img">{img(f"product-{pid}", sizes, p['name'] + ', from our own photo') if f"product-{pid}" in sizes
                             else f'<svg class="no-photo" viewBox="0 0 48 48" aria-hidden="true">{LOTUS}</svg>'}</div>
  <div class="product-body">
    <h3>{e(p['name'])}</h3><p class="tagline">{e(p['tagline'])}</p>
    <dl class="specs">{specs}</dl>
    <p class="uses"><strong>Use it for:</strong> {e(p['uses'])}</p>
    <div class="pick-actions">{add_button(p['asin'])}
      <a class="btn btn-amazon btn-sm" href="{html.escape(own_link(p))}" target="_blank" rel="{own_rel(p)}">Buy on {OWN_STORE} <span aria-hidden="true">&#8599;</span></a></div>
    <p class="note">Sold by us on {OWN_STORE}; price and delivery are shown there. Small variations are natural in
    traditional metalwork.{more}</p>
  </div>
  {extra}
</article>"""


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def pick_card(p, guide_titles, sizes):
    e = html.escape
    guide = (f'<p class="pick-guide">Related guide: <a href="{p.guide}.html">{e(guide_titles[p.guide])}</a></p>'
             if p.guide else "")
    photo = f'<div class="pick-img">{img(f"pick-{p.asin}", sizes, p.name + ", our own photo")}</div>' if p.photo else ""
    return f"""<article class="pick" id="pick-{p.asin}">
  {photo}
  <span class="kicker">{e(p.category)}</span>
  <h3>{e(p.name)}</h3>
  <p>{e(p.why)}</p>
  {guide}
  <div class="pick-actions">
    {add_button(p.asin)}
    <a class="btn btn-amazon btn-sm" href="{e(p.link)}" target="_blank" rel="sponsored nofollow noopener">View on {STORE} <span aria-hidden="true">&#8599;</span></a>
  </div>
</article>"""


def shop_pages(picks, guide_titles, sizes, videos):
    """The Shop page (our own bowls, then the Amazon.com.au picks by category), the Shortlist page and a home teaser."""
    groups = {}
    for p in picks:
        groups.setdefault(p.category, []).append(p)
    if picks:
        jump = "".join(f'<a href="#{slugify(c)}">{html.escape(c)}</a>' for c in groups) if len(groups) > 1 else ""
        listing = (f'<nav class="jump" aria-label="Categories">{jump}</nav>' if jump else "") + "".join(
            f'<section class="pick-group" id="{slugify(c)}" aria-labelledby="h-{slugify(c)}">'
            f'<h3 class="group-title" id="h-{slugify(c)}">{html.escape(c)}</h3>'
            f'<div class="picks">{"".join(pick_card(p, guide_titles, sizes) for p in ps)}</div></section>'
            for c, ps in groups.items())
    else:
        listing = (f'<div class="empty"><p><strong>Our first {STORE} picks are on their way.</strong> In the meantime, '
                   'our <a href="guides.html">guides</a> explain what to look for.</p></div>')
    own = "".join(product_card(p, sizes, videos) for p in PRODUCTS)
    # the Amazon.com.au picks section appears only once picks.csv has rows
    picks_section = f"""
<section class="wrap section" id="picks">
  <div class="section-head"><h2>Our picks <span class="store-tag">on {STORE}</span></h2></div>
  <p class="section-lede">Products we chose, each with a plain reason why. Check the current price and delivery on
  {STORE}.</p>
  {listing}
</section>""" if picks else ""
    also = f", and products we picked for Australian homes on {STORE}" if picks else ""
    shop_body = f"""
<section class="wrap section page-head"><p class="eyebrow">Shop</p><h1>Shop our bowls{" and picks" if picks else ""}</h1>
<p class="hero-lede">Our own bowls, sold by us on {OWN_STORE}{also}. Save what you like to your shortlist, then buy
it on Amazon.</p>
<p class="aff-note">There is no checkout on this site: you buy on Amazon. {DISCLOSURE}</p></section>
<section class="wrap section" id="our-bowls">
  <div class="section-head"><h2>Our own bowls <span class="store-tag">on {OWN_STORE}</span></h2>
  <a href="our-kansa.html">All photos and videos &rarr;</a></div>
  <div class="products">{own}</div>
</section>{picks_section}"""

    data = {p["asin"]: {"name": p["name"], "category": "Our own bowls", "link": own_link(p), "store": OWN_STORE}
            for p in PRODUCTS}
    data.update({p.asin: {"name": p.name, "category": p.category, "link": p.link, "store": STORE} for p in picks})
    shortlist_body = f"""
<section class="wrap section page-head"><p class="eyebrow">Shortlist</p><h1>Your shortlist</h1>
<p class="hero-lede">The products you saved. Open each one on Amazon to see today's price and delivery and to buy it
there.</p>
<p class="aff-note">We don't sell anything on this site and there is no checkout here: you buy on Amazon.
{DISCLOSURE}</p></section>
<section class="wrap section">
  <div id="shortlist" class="shortlist" aria-live="polite">
    <noscript><p>Your shortlist needs JavaScript. You can still open every product from our
    <a href="shop.html">shop page</a>.</p></noscript>
  </div>
  <p class="note">Your shortlist is saved only in this browser. It isn't sent to us, to Amazon or to anyone else.</p>
</section>
<script type="application/json" id="picks-data">{json.dumps(data).replace("</", "<\\/")}</script>"""

    teaser = ""
    if picks:
        teaser = f"""
<section class="wrap section">
  <div class="section-head"><h2>Our picks on {STORE}</h2><a href="shop.html#picks">All picks &rarr;</a></div>
  <div class="picks">{''.join(pick_card(p, guide_titles, sizes) for p in picks[:3])}</div>
</section>"""
    return shop_body, shortlist_body, teaser


def main():
    guide_titles = {g["slug"]: g["title"] for g in GUIDES}
    try:
        picks = load_picks(PICKS_CSV, guide_titles)
    except PickError as e:
        raise SystemExit(f"picks not built: {e}")
    if OUT.resolve() == (HERE / "docs").resolve() and any(p.sample for p in picks):
        raise SystemExit("sample picks may only be built into a preview folder (set SITE_OUT), never into docs/")
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    sizes = build_images()
    shutil.copy(HERE / "style.css", OUT / "style.css")
    shutil.copy(HERE / "shortlist.js", OUT / "shortlist.js")
    for p in picks:                                       # the owner's own photos of picks, when given
        if p.photo:
            sizes[f"pick-{p.asin}"] = save_webp(Image.open(p.photo).convert("RGB"), f"pick-{p.asin}", 640, 80)
    videos = build_videos()
    shop_body, shortlist_body, teaser = shop_pages(picks, guide_titles, sizes, videos)
    picks_note = (f'<p>Our <a href="shop.html#picks">{STORE} picks</a> are products we chose ourselves. Amazon '
                  f"doesn't choose or endorse them. We don't sell them: when you buy one, you buy it from {STORE} or a "
                  "seller there, on Amazon's terms.</p>") if picks else ""
    (OUT / ".nojekyll").write_text("")
    pages = {}

    cards = "".join(guide_card(g, sizes) for g in GUIDES)
    org = {"@context": "https://schema.org", "@type": "Organization", "name": SITE_NAME, "url": BASE_URL,
           "logo": BASE_URL + "favicon.svg"}
    pages["index"] = page("index", "Snsaarogya: Kansa Bell Metal, Explained Simply",
        "Plain, honest guides to Kansa bell metal: what it is, how to clean it, how to spot the real thing and how "
        "to choose Kansa gifts, from the team behind Snsaarogya Kansa bowls.", f"""
<section class="hero">
  <div class="wrap hero-grid">
    <div>
      <p class="eyebrow">Plain guides to Kansa bell metal</p>
      <h1>Traditional Kansa, explained simply.</h1>
      <p class="hero-lede">What Kansa is, how to care for it, how to spot the real thing and how to choose it as a
      gift, from the team behind Snsaarogya handmade Kansa bowls.</p>
      <p class="actions"><a class="btn" href="guides.html">Read the guides</a>
      <a class="btn btn-ghost" href="shop.html">Shop our bowls</a></p>
    </div>
    <div class="hero-img">{img('hero', sizes, 'Snsaarogya Kansa bowl and Kansa pedestal bowl, real photos', eager=True)}</div>
  </div>
</section>
<section class="wrap section">
  <div class="section-head"><h2>Start here</h2><a href="guides.html">All guides &rarr;</a></div>
  <div class="cards">{cards}</div>
</section>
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
</section>
<section class="wrap section">
  <div class="section-head"><h2>Our bowls</h2><a href="our-kansa.html">Photos and videos &rarr;</a></div>
  <div class="products">{''.join(product_card(p, sizes, videos) for p in PRODUCTS)}</div>
</section>{teaser}
<section class="wrap section promise">
  <h2>Our promise</h2>
  <div class="facts">
    <div><span class="fact-k">Measured</span><p>Every bowl is listed with its real, measured size and weight.</p></div>
    <div><span class="fact-k">Honest</span><p>No exaggerated claims: just what the metal is and how to use it.</p></div>
    <div><span class="fact-k">Practical</span><p>Plain care advice that keeps Kansa looking good for years.</p></div>
  </div>
</section>""", "Home", org)

    pages["guides"] = page("guides", "Kansa Guides", "All Snsaarogya guides to Kansa bell metal: what it is, care, "
        "comparisons with brass, copper and steel, spotting genuine Kansa and gift ideas.", f"""
<section class="wrap section page-head"><p class="eyebrow">Guides</p><h1>Everything about Kansa</h1>
<p class="hero-lede">Short, practical guides written for buyers and owners of Kansa tableware.</p></section>
<section class="wrap section"><div class="cards">{cards}</div></section>""", "Guides")

    for i, g in enumerate(GUIDES):
        others = [o for o in GUIDES if o["slug"] != g["slug"]][:3]
        mins = max(2, round(words(g["body"]) / 200))
        art = {"@context": "https://schema.org", "@type": "Article", "headline": g["title"],
               "description": g["description"], "dateModified": UPDATED, "image": BASE_URL + f"img/{g['image']}.webp",
               "author": {"@type": "Organization", "name": SITE_NAME}, "publisher": {"@type": "Organization", "name": SITE_NAME}}
        pages[g["slug"]] = page(g["slug"], g["title"], g["description"], f"""
<article class="article">
  <div class="wrap narrow">
    <nav class="crumbs" aria-label="Breadcrumb"><a href="index.html">Home</a> / <a href="guides.html">Guides</a></nav>
    <h1>{g['title']}</h1>
    <p class="meta">{mins} min read &middot; Updated {UPDATED}</p>
    <p class="aff-note">This page contains links to Amazon. {DISCLOSURE}</p>
    <figure class="article-img">{img(g['image'], sizes, g['title'], eager=True)}</figure>
    <div class="prose">{expand_shop(g['body'])}</div>
  </div>
</article>
<section class="wrap section"><div class="section-head"><h2>Keep reading</h2></div>
<div class="cards">{''.join(guide_card(o, sizes) for o in others)}</div></section>""", "Guides", art)

    pages["our-kansa"] = page("our-kansa", "Our Bowls: Photos and Videos", "Snsaarogya bowls with photos, videos "
        "and measured sizes: a 12.5 cm Kansa bowl, a 9 cm Kansa pedestal bowl and an 11.5 cm Ashtadhatu bowl.", f"""
<section class="wrap section page-head"><p class="eyebrow">Our bowls</p><h1>Our bowls, measured and weighed</h1>
<p class="hero-lede">Two Kansa (bell metal) bowls and an Ashtadhatu pedestal bowl, each with a short video, every
listing photo and its real size and weight. Tap a photo to see it full size. For care tips, see our
<a href="kansa-care.html">care guide</a>.</p>
<p class="aff-note">We sell these bowls ourselves on {OWN_STORE}. {DISCLOSURE}</p></section>
<section class="wrap section"><div class="products products-detail">{''.join(product_card(p, sizes, videos, True) for p in PRODUCTS)}</div></section>""",
        "Our Bowls")

    pages["shop"] = page("shop", "Shop", f"Snsaarogya's own Kansa and Ashtadhatu bowls on {OWN_STORE}"
        + (f", and products we picked on {STORE}" if picks else "") + ". Save them to your shortlist, then buy on Amazon.",
        shop_body, "Shop")
    pages["shortlist"] = page("shortlist", "Your Shortlist", "The products you saved from Snsaarogya. Open each one "
        "on Amazon to buy it.", shortlist_body, "Shortlist", noindex=True)

    pages["about"] = page("about", "About Snsaarogya", "Snsaarogya is a small Indian brand of handmade Kansa "
        "bell-metal tableware. This site shares plain, honest guides for Kansa buyers and owners.", f"""
<article class="article"><div class="wrap narrow prose">
<p class="eyebrow">About</p><h1>About Snsaarogya</h1>
<p class="lede">Snsaarogya is a small Indian brand of handmade Kansa (bell metal) tableware.</p>
<p>Kansa is beautiful, but buying it can be confusing: it is easy to mix up with brass, sizes are hard to judge from
photos, and many people are unsure how to care for it. We started this site to answer those questions plainly.</p>
<h2>What we stand for</h2>
<ul>
<li><strong>Real measurements.</strong> Every bowl we sell is listed with its measured size and weight.</li>
<li><strong>No exaggerated claims.</strong> We describe what the metal is and how to use it, nothing more.</li>
<li><strong>Useful guides.</strong> Our guides cover Kansa in general, not only our own products.</li>
</ul>
<h2>How we earn</h2>
<p>We sell our own Kansa bowls on Amazon, and some links on this site are Amazon affiliate links. Read our
<a href="disclosure.html">affiliate disclosure and privacy note</a> for details.</p>
<p><a class="btn" href="guides.html">Read the guides</a></p>
</div></article>""", "About")

    pages["disclosure"] = page("disclosure", "Affiliate Disclosure and Privacy", "How Snsaarogya earns from links "
        "to Amazon, and what this site does (and does not) collect about visitors.", f"""
<article class="article"><div class="wrap narrow prose">
<p class="eyebrow">Disclosure</p><h1>Affiliate disclosure and privacy</h1>
<h2>Affiliate disclosure</h2>
<p><strong>{DISCLOSURE}</strong></p>
<p>Snsaarogya is a participant in the Amazon Associates Programme, an affiliate advertising programme that lets sites
earn advertising fees by linking to Amazon. When you buy through a link marked as going to Amazon, we may earn a small
commission at no extra cost to you.</p>
{picks_note}
<p>We also sell our own Snsaarogya bowls on {OWN_STORE}. When you buy one of those, we earn from the sale as the
seller, and the "Buy on {OWN_STORE}" buttons for them are Amazon affiliate links too.</p>
<p>We don't show prices on this site because they change; the current price and delivery date are always shown on
Amazon.</p>
<h2>Privacy</h2>
<ul>
<li>This site has no cookies, no analytics, no ads trackers and no forms. We don't collect personal information.</li>
<li>Your shortlist is saved in your own browser's local storage. It never leaves your device, and the Clear shortlist
button removes it.</li>
<li>The site is hosted on GitHub Pages. GitHub may log visitors' IP addresses for security, as described in GitHub's
privacy statement.</li>
<li>When you follow a link to Amazon, Amazon's own privacy notice and cookies apply on its site.</li>
</ul>
<h2>Trademarks</h2>
<p>Amazon and the Amazon logo are trademarks of Amazon.com, Inc. or its affiliates.</p>
</div></article>""")

    pages["404"] = page("404", "Page not found", "This page could not be found.", """
<section class="wrap section page-head"><h1>Page not found</h1>
<p class="hero-lede">That page doesn't exist. Try the <a href="guides.html">guides</a> or go back
<a href="index.html">home</a>.</p></section>""")

    for slug, text in pages.items():
        (OUT / f"{slug}.html").write_text(text, encoding="utf-8")
    urls = [BASE_URL] + [BASE_URL + f"{s}.html" for s in pages if s not in {"index", "404", "shortlist"}]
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
    total = sum(words(g["body"]) for g in GUIDES)
    print(f"built {len(pages)} pages, {len(list((OUT / 'img').iterdir()))} images, {total} words of guides, "
          f"{len(picks)} {STORE_HOST} picks; claims scan clean -> {OUT}")


if __name__ == "__main__":
    main()
