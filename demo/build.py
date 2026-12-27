"""Packs the app's own screens and the pretend server into one page.

python demo/build.py            public demo, saved to docs/index.html for GitHub Pages
python demo/build.py --private  your league's name and wording, saved to private/demo.html
"""

import json
import pathlib
import sys

here = pathlib.Path(__file__).parent
root = here.parent
static = root / "league" / "static"
config = json.loads((root / "league" / "config.json").read_text())
target = root / "docs" / "index.html"
if "--private" in sys.argv:
    config.update(json.loads((root / "private" / "config.json").read_text()))
    target = root / "private" / "demo.html"

seed = json.dumps(json.loads((here / "seed.json").read_text()))
page = (static / "index.html").read_text().replace("League dues</", config["league"] + "</")
for old, new in (
    ('<link rel="stylesheet" href="/static/style.css">', f"<style>\n{(static / 'style.css').read_text()}</style>"),
    (
        "<!--DEMO-->",
        f"<script>\nconst SEED = {seed};\nconst CONFIG = {json.dumps(config)};\n{(here / 'server.js').read_text()}</script>",
    ),
    ('<script src="/static/app.js"></script>', f"<script>\n{(static / 'app.js').read_text()}</script>"),
):
    page = page.replace(old, new)
if "/static/" in page:
    sys.exit("Something still points at the server.")
target.write_text(page)
print(target.relative_to(root), len(page), "bytes")
