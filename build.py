"""Build the Snsaarogya guide site into docs/ (served by GitHub Pages).

Run: F:\\Development\\Projects\\Amazon-FBA\\.venv\\Scripts\\python build.py
After Amazon Associates approval: set ASSOCIATE_TAG (and product ASINs in content.py), rebuild, run deploy.py.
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

from content import GUIDES, PRODUCTS, UPDATED

# ---- settings -------------------------------------------------------------------------------------------------
SITE_NAME = "Snsaarogya"
BASE_URL = "https://eajayve1990.github.io/snsaarogya/"
AMAZON = "www.amazon.in"          # the store your Associates account belongs to
ASSOCIATE_TAG = ""                # e.g. "snsaarogya-21" once Amazon Associates approves the account
QA_EAGER = bool(os.environ.get("QA_EAGER"))   # screenshots only: headless capture does not scroll lazy images in
DISCLOSURE = "As an Amazon Associate I earn from qualifying purchases."

HERE = Path(__file__).parent
OUT = HERE / "docs"
FBA = Path(r"F:\Development\Projects\Amazon-FBA")
SRC = FBA / "data" / "listing_images"
BIG, PED = SRC / "Big_Bowl_Kansa", SRC / "Pedestal_Bowl_Kansa"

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
    sizes["product-kansa-bowl"] = save_webp(shadowed(big), "product-kansa-bowl", 900)
    sizes["product-kansa-pedestal-bowl"] = save_webp(shadowed(ped), "product-kansa-pedestal-bowl", 900)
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
    pages = {
        "product-kansa-bowl-dimensions": BIG / "out" / "03_dimensions.png",
        "product-kansa-bowl-details": BIG / "out" / "05_details.png",
        "product-kansa-pedestal-bowl-dimensions": PED / "out" / "03_dimensions.png",
        "product-kansa-pedestal-bowl-details": PED / "out" / "05_details.png",
    }
    for name, f in pages.items():
        sizes[name] = save_webp(Image.open(f).convert("RGB"), name, 900, 80)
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
NAV = [("index.html", "Home"), ("guides.html", "Guides"), ("our-kansa.html", "Our Kansa"), ("about.html", "About")]


def page(slug, title, description, body, active="", jsonld=None):
    canonical = BASE_URL + ("" if slug == "index" else f"{slug}.html")
    full_title = title if slug == "index" else f"{title} | {SITE_NAME}"
    nav = "".join(f'<a href="{h}"{" aria-current=\"page\"" if l == active else ""}>{l}</a>' for h, l in NAV)
    ld = f'<script type="application/ld+json">{json.dumps(jsonld)}</script>' if jsonld else ""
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
      <a href="guides.html">All guides</a><a href="our-kansa.html">Our Kansa</a>
      <a href="about.html">About</a><a href="disclosure.html">Affiliate disclosure &amp; privacy</a>
    </nav>
  </div>
  <div class="wrap fine">
    <p><strong>{DISCLOSURE}</strong> Links to Amazon on this site may be affiliate links. Amazon and the Amazon logo
    are trademarks of Amazon.com, Inc. or its affiliates.</p>
    <p>&copy; 2026 {SITE_NAME}. Updated {UPDATED}.</p>
  </div>
</footer>
</body>
</html>
"""


def expand_shop(body):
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


def product_card(p, sizes, detail=False):
    specs = "".join(f"<div><dt>{k}</dt><dd>{v}</dd></div>" for k, v in p["specs"])
    link = amazon_link(p["search"], p["asin"])
    gallery = ""
    if detail:
        gallery = '<div class="gallery">' + "".join(img(n, sizes, f"{p['name']}: listing image") for n in p["gallery"]) + "</div>"
    return f"""<article class="product" id="{p['id']}">
  <div class="product-img">{img(p['image'], sizes, p['name'] + ', real photo')}</div>
  <div class="product-body">
    <h3>{p['name']}</h3><p class="tagline">{p['tagline']}</p>
    <dl class="specs">{specs}</dl>
    <p class="uses"><strong>Use it for:</strong> {p['uses']}</p>
    <p><a class="btn btn-amazon" href="{html.escape(link)}" target="_blank" rel="sponsored nofollow noopener">View on Amazon <span aria-hidden="true">&#8599;</span></a></p>
    <p class="note">Price and delivery are shown on Amazon. Handmade, so small variations are natural.</p>
  </div>
  {gallery}
</article>"""


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    sizes = build_images()
    shutil.copy(HERE / "style.css", OUT / "style.css")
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
      <a class="btn btn-ghost" href="our-kansa.html">See our Kansa bowls</a></p>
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
  <div class="section-head"><h2>Our Kansa</h2><a href="our-kansa.html">Details &rarr;</a></div>
  <div class="products">{''.join(product_card(p, sizes) for p in PRODUCTS)}</div>
</section>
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

    pages["our-kansa"] = page("our-kansa", "Our Kansa Bowls", "Snsaarogya handmade Kansa bowls: a 12.5 cm wide "
        "Kansa bowl and a 9 cm Kansa pedestal bowl, with measured sizes and weights.", f"""
<section class="wrap section page-head"><p class="eyebrow">Our Kansa</p><h1>Handmade Kansa bowls, measured and weighed</h1>
<p class="hero-lede">Two bell-metal bowls, each listed with its real size and weight. Small handmade variations are
natural. For care tips, see our <a href="kansa-care.html">care guide</a>.</p>
<p class="aff-note">{DISCLOSURE}</p></section>
<section class="wrap section"><div class="products products-detail">{''.join(product_card(p, sizes, True) for p in PRODUCTS)}</div></section>""",
        "Our Kansa")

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
<p>We also sell our own Snsaarogya Kansa bowls on Amazon. When you buy one of those, we earn from the sale as the
seller.</p>
<p>We don't show prices on this site because they change; the current price and delivery date are always shown on
Amazon.</p>
<h2>Privacy</h2>
<ul>
<li>This site has no cookies, no analytics, no ads trackers and no forms. We don't collect personal information.</li>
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
    urls = [BASE_URL] + [BASE_URL + f"{s}.html" for s in pages if s not in {"index", "404"}]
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
    print(f"built {len(pages)} pages, {len(list((OUT / 'img').iterdir()))} images, {total} words of guides; claims scan clean")


if __name__ == "__main__":
    main()
