#!/usr/bin/env python3
"""Assemble the GitHub Pages site from an explicit allowlist of frontend files.

Only the four HTML pages, css/*.css, js/*.js and data/api/v1/**/*.json are copied.
The backend, database, CSV, scripts, tests and docs are never published. After copying,
the output is verified:

* it holds nothing but allowlisted files (no hidden files, no symlinks);
* every local src/href in the pages, and every page linked from the JS, exists in it;
* every local reference is relative, so the site works under a project URL
  (https://<user>.github.io/<repo>/) as well as at a domain root;
* the contract files the frontend fetches exist for every company.

Usage:
    python scripts/build_site.py --out "$RUNNER_TEMP/site"

The output directory must be outside the repository and must not exist or be empty.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent.parent

PAGES = ("index.html", "stock.html", "compare.html", "watchlist.html")
TREES = (("css", "*.css"), ("js", "*.js"), ("data/api/v1", "**/*.json"))
REQUIRED = ("js/api.js", "data/api/v1/meta.json", "data/api/v1/companies.json",
            "data/api/v1/summary.json")
ALLOWED = re.compile(
    r"^(?:(?:index|stock|compare|watchlist)\.html"
    r"|css/[^/]+\.css"
    r"|js/[^/]+\.js"
    r"|data/api/v1/(?:[^/]+/)*[^/]+\.json)$"
)
API_DEFAULT = "`data/api/v1/${path}.json`"         # relative static base in js/api.js
ROOT_PATH_IN_JS = re.compile(r"""["'`]/(?!/)[\w.-]""")  # "/css/..", '/data/..', `/stock.html`
PAGE_IN_JS = re.compile(r"""["'`]([\w-]+\.html)""")


class BuildError(Exception):
    pass


def selected_files(root: Path = ROOT) -> list[str]:
    """Relative paths of every allowlisted file in the repository, sorted."""
    files = [p for p in PAGES]
    for folder, pattern in TREES:
        files += [p.relative_to(root).as_posix() for p in (root / folder).glob(pattern) if p.is_file()]
    for rel in files:
        path = root / rel
        if any(part.startswith(".") for part in Path(rel).parts):
            raise BuildError(f"hidden file in the allowlist: {rel}")
        if path.is_symlink():
            raise BuildError(f"symlinks are not published: {rel}")
        if not path.is_file():
            raise BuildError(f"missing source file: {rel}")
    return sorted(files)


def prepare_out(out: Path, root: Path = ROOT) -> Path:
    out = out.resolve()
    if out == root or root in out.parents:
        raise BuildError(f"output must be outside the repository: {out}")
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise BuildError(f"output must not exist or must be an empty directory: {out}")
    out.mkdir(parents=True, exist_ok=True)
    return out


def copy_site(out: Path, root: Path = ROOT) -> list[str]:
    files = selected_files(root)
    for rel in files:
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / rel, dest)
    return files


class _Refs(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs: list[str] = []

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name in ("src", "href") and value:
                self.refs.append(value)


def local_refs(html: str) -> list[str]:
    parser = _Refs()
    parser.feed(html)
    out = []
    for ref in parser.refs:
        parts = urlsplit(ref)
        if parts.scheme or parts.netloc or ref.startswith(("#", "//")):
            continue                                      # external or same-page anchor
        out.append(ref)
    return out


def verify(out: Path) -> list[str]:
    """Check the assembled site; return the sorted list of its files."""
    problems: list[str] = []
    files = []
    for path in sorted(out.rglob("*")):
        rel = path.relative_to(out).as_posix()
        if path.is_symlink():
            problems.append(f"symlink: {rel}")
        elif path.is_file():
            files.append(rel)
            if not ALLOWED.match(rel) or any(p.startswith(".") for p in Path(rel).parts):
                problems.append(f"not an approved frontend file: {rel}")
    present = set(files)
    problems += [f"missing required file: {rel}" for rel in REQUIRED + PAGES if rel not in present]

    for page in PAGES:
        if page not in present:
            continue
        for ref in local_refs((out / page).read_text(encoding="utf-8")):
            path = urlsplit(ref).path
            if path.startswith("/"):
                problems.append(f"{page}: root-absolute reference breaks under a project URL: {ref}")
            elif path and path not in present:
                problems.append(f"{page}: reference to a file that is not published: {ref}")

    for rel in (f for f in files if f.endswith(".js")):
        text = (out / rel).read_text(encoding="utf-8")
        for match in ROOT_PATH_IN_JS.finditer(text):
            line = text.count("\n", 0, match.start()) + 1
            problems.append(f"{rel}:{line}: root-absolute path breaks under a project URL")
        for page in PAGE_IN_JS.findall(text):
            if page not in present:
                problems.append(f"{rel}: links to a page that is not published: {page}")
    if "js/api.js" in present and API_DEFAULT not in (out / "js/api.js").read_text(encoding="utf-8"):
        problems.append("js/api.js: static data base is not the relative data/api/v1/ path")

    if "data/api/v1/companies.json" in present:
        companies = json.loads((out / "data/api/v1/companies.json").read_text(encoding="utf-8"))
        if not companies:
            problems.append("companies.json lists no company")
        for company in companies:
            for kind in ("prices", "metrics"):
                rel = f"data/api/v1/{kind}/{company['ticker']}.json"
                if rel not in present:
                    problems.append(f"missing contract file: {rel}")

    if problems:
        raise BuildError("site verification failed:\n  " + "\n  ".join(problems))
    return files


def build(out: Path, root: Path = ROOT) -> list[str]:
    out = prepare_out(out, root)
    copy_site(out, root)
    return verify(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--out", required=True, type=Path,
                        help="empty or new directory outside the repository")
    args = parser.parse_args(argv)
    try:
        files = build(args.out)
    except BuildError as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return 1
    for rel in files:
        print(rel)
    print(f"Site OK: {len(files)} files in {args.out.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
