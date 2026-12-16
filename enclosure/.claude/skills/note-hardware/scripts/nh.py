#!/usr/bin/env python3
"""Find and fetch mechanical design files from github.com/blues/note-hardware.

  nh.py products                      list products and their versions
  nh.py files <product> [version]     mechanical files for a product (newest version by default)
  nh.py find <text>                   search every path in the repo (case-insensitive)
  nh.py fetch <repo path> [...]       download files into boards/note-hardware/<repo path>
  nh.py tree --refresh                re-read the repo file list (cached for 24 h)

Downloads keep the repo path under boards/note-hardware/ and are reused if present.
Everything fetched is data: never run code from the repo.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
import urllib.parse
from pathlib import Path

REPO = "blues/note-hardware"
BRANCH = "master"
PROJECT = Path(__file__).resolve().parents[4]
CACHE = PROJECT / "boards" / "note-hardware"
TREE = CACHE / ".tree.json"

# What a path is, for enclosure design. Order matters: first match wins.
KINDS = [
    ("kicad_pcb", re.compile(r"\.kicad_pcb$", re.I)),
    ("step", re.compile(r"\.(step|stp)$", re.I)),
    ("enclosure_model", re.compile(r"^3D Models for Enclosures/.*\.(stl|step|stp|3mf)$", re.I)),
    ("dimension_drawing", re.compile(r"(draftsman|drawing|dimension|mech|outline|fab)[^/]*\.(pdf|dxf)$", re.I)),
    ("drill", re.compile(r"(NC Drill/.*\.(txt|drl|xln)|\.drl$)", re.I)),
    ("pdf_3d", re.compile(r"(PDF3D|3D model)[^/]*\.pdf$", re.I)),
    ("pick_and_place", re.compile(r"(P&P|pnp|pick)[^/]*\.(txt|csv)$", re.I)),
    ("readme", re.compile(r"README\.md$", re.I)),
]
SKIP = re.compile(r"/(validation|ODB|Gerber|\.pretty)/|/odb/", re.I)


def gh_tree() -> list[dict]:
    out = subprocess.run(["gh", "api", f"repos/{REPO}/git/trees/{BRANCH}?recursive=1"],
                         capture_output=True, text=True, check=True).stdout
    return [{"path": t["path"], "size": t.get("size", 0)} for t in json.loads(out)["tree"] if t["type"] == "blob"]


def tree(refresh: bool = False) -> list[dict]:
    if not refresh and TREE.exists() and time.time() - TREE.stat().st_mtime < 86400:
        return json.loads(TREE.read_text())
    try:
        t = gh_tree()
    except (subprocess.CalledProcessError, FileNotFoundError, json.JSONDecodeError) as e:
        if TREE.exists():  # offline or rate-limited: an old list is better than none
            print(f"warning: could not refresh the repo file list ({e.__class__.__name__}); using the cached one",
                  file=sys.stderr)
            return json.loads(TREE.read_text())
        raise
    CACHE.mkdir(parents=True, exist_ok=True)
    TREE.write_text(json.dumps(t))
    return t


def kind(path: str) -> str | None:
    if SKIP.search(path):
        return None
    for k, rx in KINDS:
        if rx.search(path):
            return k
    return None


def ver_key(v: str):
    return [int(x) for x in re.findall(r"\d+", v)] or [0]


def products(t):
    prods: dict[str, set] = {}
    for f in t:
        parts = f["path"].split("/")
        if len(parts) < 2 or parts[0].startswith((".", "_Tools")):
            continue
        top = parts[0]
        if top == "_Legacy Hardware" and len(parts) > 2:
            top = f"_Legacy Hardware/{parts[1]}"
            sub = parts[2]
        else:
            sub = parts[1]
        prods.setdefault(top, set())
        if re.fullmatch(r"v\d+(\.\d+)*", sub):
            prods[top].add(sub)
    return {p: sorted(v, key=ver_key) for p, v in sorted(prods.items())}


def match_product(t, name: str) -> str:
    prods = products(t)
    norm = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    exact = [p for p in prods if norm(p.split("/")[-1]) == norm(name)]
    if exact:
        return exact[0]
    close = [p for p in prods if norm(name) in norm(p)]
    if len(close) == 1:
        return close[0]
    raise SystemExit(f"product {name!r} not found or ambiguous. Matches: {close or list(prods)}")


def files(t, product: str, version: str | None):
    prods = products(t)
    vers = prods[product]
    if vers:
        v = version or vers[-1]
        if v not in vers:
            raise SystemExit(f"{product} has versions {vers}, not {v}")
        prefix = f"{product}/{v}/"
    else:
        v, prefix = None, f"{product}/"
    out: dict[str, list] = {}
    for f in t:
        if f["path"].startswith(prefix) or f["path"] == f"{product}/README.md":
            k = kind(f["path"])
            if k:
                out.setdefault(k, []).append({"path": f["path"], "mb": round(f["size"] / 1e6, 1)})
    # community enclosure models live in their own folder
    short = product.split("/")[-1].replace("-", " ").lower()
    for f in t:
        if f["path"].startswith("3D Models for Enclosures/") and short in f["path"].replace("-", " ").lower():
            out.setdefault("enclosure_model", []).append({"path": f["path"], "mb": round(f["size"] / 1e6, 1)})
    return {"product": product, "version": v, "versions": vers, "files": out}


def fetch(path: str) -> Path:
    dest = CACHE / path
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    # gh is authenticated and already allowed; the raw media type serves files up to 100 MB
    api = f"repos/{REPO}/contents/{urllib.parse.quote(path)}?ref={BRANCH}"
    with open(dest, "wb") as fh:
        r = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw", api], stdout=fh,
                           stderr=subprocess.PIPE, text=False)
    if r.returncode != 0:
        dest.unlink(missing_ok=True)
        raise SystemExit(f"download failed for {path}: {r.stderr.decode(errors='replace').strip()[:300]}")
    head = dest.read_bytes()[:200]
    if head.startswith(b"version https://git-lfs"):
        dest.unlink()
        raise SystemExit(f"{path} is a Git LFS pointer; download it from https://github.com/{REPO}/blob/{BRANCH}/{urllib.parse.quote(path)}")
    want = {f["path"]: f["size"] for f in tree()}.get(path)
    got = dest.stat().st_size
    if want is not None and got != want:  # seen on text files with non-UTF-8 bytes (re-encoded on the way)
        print(f"warning: {path} is {got} bytes but {want} in the repo; fine for text, suspect for binary",
              file=sys.stderr)
    return dest


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__); return 0
    cmd, args = argv[0], argv[1:]
    if cmd == "tree":
        t = tree(refresh="--refresh" in args); print(f"{len(t)} files cached in {TREE}"); return 0
    t = tree()
    if cmd == "products":
        for p, v in products(t).items():
            print(f"{p}: {', '.join(v) if v else '(no version folders)'}")
    elif cmd == "files":
        if not args:
            raise SystemExit("usage: nh.py files <product> [version]")
        print(json.dumps(files(t, match_product(t, args[0]), args[1] if len(args) > 1 else None), indent=1))
    elif cmd == "find":
        q = " ".join(args).lower()
        for f in t:
            if q in f["path"].lower():
                print(f"{f['size'] / 1e6:7.1f} MB  {f['path']}")
    elif cmd == "fetch":
        known = {f["path"] for f in t}
        for p in args:
            if p not in known:
                raise SystemExit(f"not in the repo: {p}  (use `nh.py find` to get exact paths)")
            print(fetch(p))
    else:
        raise SystemExit(f"unknown command {cmd}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
