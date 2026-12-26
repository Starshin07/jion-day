"""Puts the shop's details into a private copy of the film: renders/build/ (not in git).
usage (from restaurant-promo/): python3 scripts/build.py shop-info.json"""
import json, re, shutil, sys, html
from pathlib import Path
info = json.loads(Path(sys.argv[1]).read_text())
out = Path("renders/build"); shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
for p in ("compositions", "assets"): shutil.copytree(p, out / p)
for p in ("hyperframes.json", "meta.json", "package.json"): shutil.copy(p, out / p)
def fill(m):
    v = json.loads(html.unescape(m[1])); v.update({k: info[k] for k in v if k in info})
    return "data-variable-values='" + json.dumps(v, ensure_ascii=False).replace("'", "&#39;") + "'"
(out / "index.html").write_text(re.sub(r"data-variable-values='([^']*)'", fill, Path("index.html").read_text()))
