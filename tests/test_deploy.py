"""deploy.py's live check: what counts as 'exactly this build' on GitHub and on Cloudflare."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import deploy  # noqa: E402

BEACON = ('<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js/vce7" integrity="sha512-x" '
          'data-cf-beacon=\'{"token":"48bc"}\' crossorigin="anonymous"></script>\n')


def test_cloudflare_addresses_drop_html():
    assert deploy.address(deploy.DOMAIN, "about.html") == "about"
    assert deploy.address(deploy.DOMAIN, "index.html") == ""
    assert deploy.address(deploy.DOMAIN, "in/index.html") == "in/"
    assert deploy.address(deploy.DOMAIN, "in/kansa-bowl.html") == "in/kansa-bowl"
    assert deploy.address(deploy.SITE, "in/index.html") == "in/index.html"


def test_only_cloudflares_analytics_script_is_ignored():
    built = "<footer>x</footer>\n</body>\n</html>\n"
    assert deploy.same_page(built, built.replace("</body>", BEACON + "</body>"))
    assert not deploy.same_page(built, built.replace("</body>", '<script src="https://evil.example/x.js"></script>\n</body>'))
    assert not deploy.same_page(built, built.replace("x", "y"))
