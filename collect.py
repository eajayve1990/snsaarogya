"""Collect Amazon picks: you browse Amazon yourself; this lists every product link you copy, then adds them to
products.csv when you say yes (saving products.csv puts them on the website).

Start it by double-clicking "Collect Amazon picks.bat". In your browser, open a product on Amazon.in or
Amazon.com.au and copy its address (Ctrl+L, then Ctrl+C) or its SiteStripe link. It shows up here with a name.

It never opens Amazon pages itself. Amazon's Conditions of Use forbid robots and scrapers, and breaking them can
close the Associates accounts that pay the commission. It only reads the clipboard on this PC, keeps nothing that
isn't an Amazon product link, and sends nothing anywhere (a SiteStripe short link is checked one redirect deep,
exactly as the website build does).
"""
import csv
import io
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

from products import (ASIN_PATH, BY_HOST, FORBIDDEN, NAME_LIMIT, REDIRECT_HOSTS, STORES, LinkCache, ProductError,
                      check_link, final_target, read_rows)

HERE = Path(__file__).resolve().parent
CSV = HERE / "products.csv"
CACHE = HERE / "link-check.json"
FBA = Path(r"F:\Development\Projects\Amazon-FBA")      # the project's claims scanner, which the build also runs
MAX_WORDS = 12

INTRO = """
Collect Amazon picks
--------------------
1. In your browser, sign in to Amazon.in or Amazon.com.au and open Best Sellers
   (www.amazon.in/gp/bestsellers or www.amazon.com.au/gp/bestsellers). Pick a high-commission category:
     India:     Beauty 6.4%, Watches 6%, Bags & Luggage 5.63%, Clothing 5.63%, Shoes 5.25%
     Australia: Kitchen, Home, Clothing, Luggage, Tools 10%; Beauty, Toys 8%
     Skip:      India Electronics 2.24%, Mobiles 1%, Apple 0%; Australia Health & Personal Care 0%
   (Rates as published in Dec 2026; Associates Central has your current ones.)
2. Open a product and copy its address (Ctrl+L, then Ctrl+C), or copy its SiteStripe link (any kind).
   It appears below. Do the same for each product you want.
3. Press Enter in this window when you're done. Nothing is added until you say yes.
"""


class Skip(Exception):
    """A copied Amazon link that can't be added; the message says why."""


def pick(text):
    """Copied text -> (link, name guess) if it is an Amazon.in / Amazon.com.au product link, else None.

    A full product address becomes the plain tagged link https://www.amazon.in/dp/ASIN?tag=snsaarogya-21 (any other
    tag or tracking in it is dropped). A SiteStripe short link (amzn.to, link.amazon ...) is kept exactly as copied
    and checked later."""
    text = (text or "").strip()
    if not text.startswith("https://") or any(c.isspace() for c in text):
        return None
    u = urlsplit(text)
    host = u.netloc.lower()
    if host in REDIRECT_HOSTS:
        return (text, "") if len(u.path) > 1 else None
    store = BY_HOST.get(host) or BY_HOST.get("www." + host)
    m = ASIN_PATH.match(u.path) if store else None
    if not m:
        return None
    return f"https://{store.host}/dp/{m.group(1)}?tag={store.tag}", name_from(u.path)


def name_from(path):
    """Amazon addresses start with a short form of the title: /Pigeon-Electric-Kettle/dp/... -> 'Pigeon Electric Kettle'.
    (The full title isn't in the address: paste it over this name in Excel if you want Amazon's exact title.)"""
    first = path.split("/")[1] if path.count("/") > 1 else ""
    guess = "" if first in ("", "dp", "gp") else " ".join(re.split(r"[-_+\s]+", unquote(first)))
    return " ".join(guess.split()[:MAX_WORDS])


def claims_in(name):
    """What the project's claims scanner (run on every page at build time) would object to in this name."""
    if str(FBA) not in sys.path:
        sys.path.insert(0, str(FBA))
    from app.modules.compliance import claims
    return [f.match for f in claims.scan({"name": name})]


def name_problem(name):
    if not name:
        return "The link has no product name in it."
    if len(name) > NAME_LIMIT:
        return f"The name is {len(name)} characters; keep it under {NAME_LIMIT}."
    hit = FORBIDDEN.search(name)
    if hit:
        return f"The name mentions a price, rating or deal ({hit.group(0)!r}), which Amazon's rules leave to Amazon."
    found = claims_in(name)
    if found:
        return f"The name has wording the website refuses ({', '.join(repr(f) for f in found)})."
    return ""


def to_row(text, cache, have, ask):
    """A copied text -> (name, link, store, asin) for a new product; None if it isn't an Amazon product link.
    Raises Skip for an Amazon link that can't go on the site. `have` holds (store code, ASIN) already listed."""
    got = pick(text)
    if got is None:
        return None
    link, name = got
    try:
        asin, store = check_link(link, cache)
    except ProductError as e:
        raise Skip(str(e)) from None
    if (store.code, asin) in have:
        raise Skip(f"{asin} is already on your {store.country} list")
    name = " ".join((name or name_from(urlsplit(final_target(link, cache)).path)).split())
    while (problem := name_problem(name)):
        name = " ".join(ask(f"{problem}\n   Type a short name for this {store.name} product ({asin}), "
                            "or just press Enter to skip it: ").split())
        if not name:
            raise Skip("skipped (no name)")
    have.add((store.code, asin))
    return name, link, store, asin


def listed(path, cache):
    """(store code, ASIN) of every product already in products.csv."""
    out = set()
    for row in read_rows(path) if Path(path).exists() else []:
        link = (row.get("affiliate_link") or "").strip()
        try:
            asin, store = check_link(link, cache)
        except ProductError:
            continue                                    # the build reports bad rows; here they just can't clash
        out.add((store.code, asin))
    return out


def append(path, rows):
    """Add (name, link) rows to the end of products.csv, in the encoding the file already has."""
    path = Path(path)
    data = path.read_bytes() if path.exists() else "name,affiliate_link\r\n".encode("utf-8-sig")
    try:
        data.decode("utf-8-sig")
        encoding = "utf-8"
    except UnicodeDecodeError:
        encoding = "cp1252"                             # Excel's plain "CSV (Comma delimited)"
    buf = io.StringIO()
    csv.writer(buf, lineterminator="\r\n").writerows(rows)
    sep = b"" if not data or data.endswith(b"\n") else b"\r\n"
    path.write_bytes(data + sep + buf.getvalue().encode(encoding, errors="replace"))


def main():
    import msvcrt
    import tkinter
    root = tkinter.Tk()
    root.withdraw()

    def clipboard():
        try:
            return root.clipboard_get()
        except tkinter.TclError:                        # empty clipboard, or a picture
            return ""

    cache = LinkCache(CACHE)
    have = listed(CSV, cache)
    picks = []
    print(INTRO)
    print("Waiting for links... (Enter = done)\n")
    last = clipboard()                                  # ignore whatever was copied before starting
    while True:
        if msvcrt.kbhit() and msvcrt.getwch() in "\r\n":
            break
        now = clipboard()
        if now != last:
            last = now
            try:
                row = to_row(now, cache, have, lambda q: (print("\a", end=""), input("   " + q))[1])
            except Skip as e:
                print(f"   - not added: {e}")
                row = None
            if row:
                picks.append(row)
                name, _, store, asin = row
                print(f"{len(picks):>3}. {store.country:<9} {name}  ({asin})")
        time.sleep(0.4)

    if not picks:
        print("\nNo products copied. Nothing changed.")
        return
    counts = ", ".join(f"{sum(r[2] is s for r in picks)} {s.country}" for s in STORES if any(r[2] is s for r in picks))
    if input(f"\nAdd these {len(picks)} products ({counts}) to your website now? (y/n): ").strip().lower() != "y":
        print("Nothing changed.")
        return
    while True:
        try:
            append(CSV, [(name, link) for name, link, _, _ in picks])
            break
        except PermissionError:
            input("products.csv is open in Excel. Close it, then press Enter here to try again.")
    print(f"\nAdded {len(picks)} products to products.csv. The website updates itself in a few minutes, and you get "
          "the usual notice when they're live.\nTo change a name or the order, edit products.csv in Excel as before.")


if __name__ == "__main__":
    main()
