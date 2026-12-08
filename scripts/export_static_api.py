#!/usr/bin/env python3
"""Export API contract v1 as static JSON snapshots for GitHub Pages.

Writes data/api/v1/<path>.json for every document of the contract, using the same
builder module as the Flask API (backend/models/contract.py), so
GET /api/v1/<path> and data/api/v1/<path>.json carry identical JSON.

Reads the SQLite database (read-only), the same source as the Flask API; it never
reads data/stocks.csv and never writes to the database.

Usage:
    python scripts/export_static_api.py            # (re)write the snapshots
    python scripts/export_static_api.py --check    # exit 1 if snapshots are stale
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

from models import contract  # noqa: E402
from paths import STATIC_API_DIR, db_path  # noqa: E402
from repository import load_prices_frame  # noqa: E402

DEFAULT_OUT = STATIC_API_DIR


def render(document) -> str:
    """Canonical, deterministic serialization (compact, sorted keys, UTF-8)."""
    return json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")) + "\n"


def build(db: Path | None = None) -> dict[str, str]:
    """Map of relative file path (e.g. 'prices/IAM.json') -> file content, from SQLite."""
    df = load_prices_frame(db or db_path())
    return {f"{path}.json": render(doc) for path, doc in contract.all_documents(df).items()}


def stale_files(files: dict[str, str], out_dir: Path) -> list[str]:
    stale = [rel for rel, content in files.items()
             if not (out_dir / rel).is_file() or (out_dir / rel).read_text(encoding="utf-8") != content]
    extra = [str(p.relative_to(out_dir)) for p in out_dir.rglob("*.json")
             if str(p.relative_to(out_dir)) not in files] if out_dir.is_dir() else []
    return sorted(stale + extra)


def write(files: dict[str, str], out_dir: Path) -> None:
    for rel, content in files.items():
        target = out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export API v1 static JSON snapshots.")
    parser.add_argument("--db", type=Path, default=None,
                        help="SQLite database (default: $CASABOURSE_DB or backend/casabourse.db)")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--check", action="store_true", help="Only verify; exit 1 if stale")
    args = parser.parse_args(argv)

    files = build(args.db)
    if args.check:
        stale = stale_files(files, args.out)
        for rel in stale:
            print(f"stale: {rel}")
        print("Static API snapshots are " + ("STALE" if stale else "up to date"))
        return 1 if stale else 0

    write(files, args.out)
    print(f"Wrote {len(files)} files to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
