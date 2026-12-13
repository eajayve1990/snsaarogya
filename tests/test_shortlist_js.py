"""shortlist.js in headless Microsoft Edge: add, toggle, render, remove, clear, retired picks and HTML-safe names.

Edge 158 hands the page to a second process that doesn't inherit stdout, so --dump-dom prints nothing to a pipe.
The page reports through console.log instead, which --enable-logging writes to chrome_debug.log in the profile.
"""
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EDGE = Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
KEY = "snsaarogya-shortlist-v1"
A, B = "in:B0AAAAAAA1", "au:B0AAAAAAA1"   # one ASIN, two countries' stores
DATA = {
    A: {"name": "Kansa katori", "category": "Our own bowls", "link": f"https://www.amazon.in/dp/{A[3:]}", "store": "Amazon.in"},
    B: {"name": "<img src=x onerror=alert(1)>", "category": "Brass", "link": f"https://www.amazon.com.au/dp/{B[3:]}?tag=snsaarogya-22"},
}

SCENARIO = """
const K = "%(key)s", out = {};
const store = () => JSON.parse(localStorage.getItem(K) || "[]");
const click = sel => document.querySelector(sel).click();
const snap = () => ({store: store(), count: document.querySelector("[data-count]").textContent,
  countHidden: document.querySelector("[data-count]").hidden,
  items: document.querySelectorAll(".sl-item").length,
  pressed: [...document.querySelectorAll("[data-add]")].map(b => b.getAttribute("aria-pressed")),
  buttonsHidden: [...document.querySelectorAll("[data-add]")].map(b => b.hidden)});
out.start = snap();                                    // retired pick and junk dropped, A kept
click('[data-add="%(b)s"]'); out.addB = snap();
const h3 = document.querySelectorAll(".sl-item h3")[1];
out.safeName = h3.textContent; out.imgs = document.querySelectorAll("#shortlist img").length;
const buy = document.querySelector(".sl-item a");
out.buy = {href: buy.href, target: buy.target, rel: buy.rel, text: buy.textContent};
click('[data-add="%(a)s"]'); out.toggleA = snap();
click('[data-remove="%(b)s"]'); out.removeB = snap();
out.empty = document.querySelector("#shortlist .empty") !== null;
click('[data-add="%(a)s"]'); click('[data-add="%(b)s"]'); click("[data-clear]"); out.cleared = snap();
console.log("SL_RESULT " + JSON.stringify(out));
"""


@pytest.mark.skipif(not EDGE.exists(), reason="Microsoft Edge not installed")
def test_shortlist_in_edge(tmp_path):
    shutil.copy(ROOT / "shortlist.js", tmp_path / "shortlist.js")
    seed = json.dumps(["in:B0RETIRED1", "<img>", "B0AAAAAAA1", A])   # retired, junk, old format
    page = f"""<!doctype html><html><head><meta charset="utf-8">
<script>localStorage.setItem("{KEY}", {json.dumps(seed)});</script>
<script src="shortlist.js"></script></head><body>
<a href="shortlist.html">Shortlist<span data-count hidden></span></a>
<button data-add="{A}" hidden>Add</button><button data-add="{B}" hidden>Add</button>
<div id="shortlist"></div>
<script type="application/json" id="picks-data">{json.dumps(DATA).replace("</", "<\\/")}</script>
<script>document.addEventListener("DOMContentLoaded", () => {{ {SCENARIO % {"key": KEY, "a": A, "b": B}} }});</script>
</body></html>"""
    (tmp_path / "t.html").write_text(page, encoding="utf-8")
    profile = tmp_path / "profile"
    try:                                              # the result is read from Edge's log below, not its exit
        subprocess.run([str(EDGE), "--headless", "--disable-gpu", "--no-first-run", "--disable-extensions",
                        "--enable-logging", "--v=0", f"--user-data-dir={profile}", "--dump-dom",
                        (tmp_path / "t.html").as_uri()], capture_output=True, timeout=90)
    except subprocess.TimeoutExpired:                 # Edge sometimes lingers after writing the result: it is killed
        pass
    log, found = profile / "chrome_debug.log", None
    for _ in range(120):                              # Edge's first start in a fresh profile takes ~45 s
        text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        found = re.search(r'"SL_RESULT (\{.*\})", source', text) or (
            re.search(r"CONSOLE.*(?:Error|error).*", text) if "Uncaught" in text else None)
        if found:
            break
        time.sleep(1)
    for _ in range(60):                               # let Edge exit and release the profile before pytest moves on
        if not (profile / "lockfile").exists():
            break
        time.sleep(1)
    assert found and found.group(0).startswith('"SL_RESULT'), f"no result from Edge: {found and found.group(0)}"
    out = json.loads(found.group(1))

    assert out["start"] == {"store": [A], "count": "1", "countHidden": False, "items": 1,
                            "pressed": ["true", "false"], "buttonsHidden": [False, False]}
    assert out["addB"]["store"] == [A, B] and out["addB"]["count"] == "2" and out["addB"]["items"] == 2
    assert out["safeName"] == DATA[B]["name"] and out["imgs"] == 0           # names are text, never HTML
    assert out["buy"] == {"href": DATA[A]["link"], "target": "_blank", "rel": "sponsored nofollow noopener",
                          "text": "Buy on Amazon.in \u2197"}                  # each item names its own store
    assert out["toggleA"]["store"] == [B] and out["toggleA"]["pressed"] == ["false", "true"]
    assert out["removeB"]["store"] == [] and out["removeB"]["countHidden"] is True and out["empty"] is True
    assert out["cleared"]["store"] == [] and out["cleared"]["items"] == 0
