"""Publish docs/: push it to GitHub, which serves it at https://eajayve1990.github.io/snsaarogya/ and from which
Cloudflare serves https://snsaarogya.com/ (Workers Builds redeploys by itself on every push to main; see wrangler.jsonc).

Run after build.py: F:\\Development\\Projects\\Amazon-FBA\\.venv\\Scripts\\python deploy.py
Uses the GitHub token already stored in Git Credential Manager (read in memory, never printed) and commits with the
account's no-reply email, because GitHub blocks pushes that expose a private email.
"""
import json
import os
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

OWNER, REPO, BRANCH = "eajayve1990", "snsaarogya", "main"
HERE = Path(__file__).parent
SITE = f"https://{OWNER}.github.io/{REPO}/"
DOMAIN = "https://snsaarogya.com/"
ENV = {**os.environ, "GCM_INTERACTIVE": "never", "GIT_TERMINAL_PROMPT": "0"}
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
# Cloudflare refuses Python's default user agent (HTTP 403) and adds its Web Analytics script to pages it serves
CF_BEACON = re.compile(r'<script[^>]*static\.cloudflareinsights\.com/beacon[^>]*></script>\n?')
TRAILER = "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"


def git(*args, check=True):
    r = subprocess.run(["git", *args], cwd=HERE, env=ENV, capture_output=True, text=True)
    if check and r.returncode:
        raise RuntimeError(f"git {args[0]} failed: {r.stderr.strip()}")
    return r.stdout.strip()


def token():
    r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       env=ENV, capture_output=True, text=True, timeout=30)
    tok = next((l[9:] for l in r.stdout.splitlines() if l.startswith("password=")), "")
    if not tok:
        raise RuntimeError("no GitHub credential stored in Git Credential Manager")
    return tok


def api(method, path, body=None):
    req = urllib.request.Request(f"https://api.github.com{path}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token()}", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        return e.code, {}


def main():
    assert (HERE / "docs" / "index.html").exists(), "run build.py first"
    if "QA_EAGER" in (HERE / "docs" / "index.html").read_text(encoding="utf-8") or \
            'decoding="sync"' in (HERE / "docs" / "index.html").read_text(encoding="utf-8"):
        raise SystemExit("docs/ is a QA build; rebuild without QA_EAGER first")

    if api("GET", f"/repos/{OWNER}/{REPO}")[0] != 200:
        status, _ = api("POST", "/user/repos", {"name": REPO, "private": False, "has_wiki": False,
                        "description": "Plain, honest guides to Kansa bell metal from Snsaarogya", "homepage": SITE})
        assert status == 201, f"could not create repo (HTTP {status})"
        print("created public repo", f"github.com/{OWNER}/{REPO}")

    if not (HERE / ".git").exists():
        git("init", "-b", BRANCH)
        git("remote", "add", "origin", f"https://github.com/{OWNER}/{REPO}.git")
    (HERE / ".gitignore").write_text("__pycache__/\n*.pyc\n.pytest_cache/\ntests/.tmp/\n"
                                 "~$*\n.autoupdate-state\n.autoupdate.lock\nUPDATE-STATUS.txt\nautoupdate.log\nphotos/\n")
    uid = api("GET", "/user")[1]["id"]
    git("config", "user.email", f"{uid}+{OWNER}@users.noreply.github.com")
    git("config", "user.name", OWNER)
    git("add", "-A")
    if git("status", "--porcelain"):
        git("commit", "-q", "-m", f"Publish Snsaarogya guide site\n\n{TRAILER}")
    git("push", "-q", "-u", "origin", BRANCH)
    print("pushed", git("rev-parse", "--short", "HEAD"))

    if api("GET", f"/repos/{OWNER}/{REPO}/pages")[0] == 404:
        status, _ = api("POST", f"/repos/{OWNER}/{REPO}/pages", {"source": {"branch": BRANCH, "path": "/docs"}})
        assert status == 201, f"could not enable GitHub Pages (HTTP {status})"
        print("enabled GitHub Pages from /docs")

    for _ in range(60):                                   # up to ~5 minutes for the Pages build
        _, b = api("GET", f"/repos/{OWNER}/{REPO}/pages/builds/latest")
        if b.get("status") == "built":
            break
        if b.get("status") == "errored":
            raise SystemExit(f"Pages build failed: {b.get('error')}")
        time.sleep(5)

    docs = HERE / "docs"
    pages = {p.relative_to(docs).as_posix(): p.read_text(encoding="utf-8")
             for p in docs.rglob("*.html") if p.name != "404.html"}
    sites = [SITE] + ([DOMAIN] if serves(DOMAIN) else [])   # the domain counts once Cloudflare Pages answers for it
    for _ in range(30):                                   # the CDNs can lag the push by a minute or two
        bad = []
        for site in sites:
            for name, built in pages.items():
                try:
                    url = site + address(site, name) + f"?v={int(time.time())}"
                    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
                        if r.status != 200 or not same_page(built, r.read().decode("utf-8")):  # exactly this build
                            bad.append(site + name)
                except urllib.error.URLError:
                    bad.append(site + name)
        if not bad:
            break
        time.sleep(10)
    if bad:
        raise SystemExit(f"not live yet: {bad[:5]}")
    print(f"verified {len(pages)} pages live at {' and '.join(sites)}")


def address(site, name):
    """Cloudflare serves pages without .html (it redirects about.html to about, in/index.html to in/)."""
    if site == SITE:
        return name
    return name[:-len("index.html")] if name.endswith("index.html") else name.removesuffix(".html")


def same_page(built, live):
    """The live page is exactly the built one, apart from the analytics script Cloudflare adds."""
    return CF_BEACON.sub("", live) == built


def serves(site):
    """True once the domain's DNS answers (i.e. once it's connected to Cloudflare Pages)."""
    try:
        socket.getaddrinfo(site.split("/")[2], 443)
        return True
    except socket.gaierror:
        return False


if __name__ == "__main__":
    main()
