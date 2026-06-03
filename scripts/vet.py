#!/usr/bin/env python3
"""Vetting tools for the study vault.

  python scripts/vet.py status            # vetted/unvetted counts per subject
  python scripts/vet.py list              # list unvetted files
  python scripts/vet.py lint              # check invariants (non-zero exit on failure)
  python scripts/vet.py approve <file>    # mark a file vetted (after a human checked it)
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pipeline import frontmatter as fm  # noqa: E402
from pipeline.config import REPO_ROOT  # noqa: E402

STUDY_DIR = REPO_ROOT / "study"
REVIEW_TAG = "flashcards"  # the tag Obsidian Spaced Repetition scans
UNVETTED_TAG = "unvetted"


def _docs():
    for path in sorted(STUDY_DIR.rglob("*.md")):
        posix = path.as_posix()
        if path.name.lower() == "readme.md":
            continue
        if "/Templates/" in posix or "/.obsidian/" in posix:
            continue
        yield fm.load(path)


def cmd_status(_args) -> int:
    counts: dict[str, dict[str, int]] = {}
    for d in _docs():
        subj = str(d.meta.get("subject", "_unknown"))
        c = counts.setdefault(subj, {"vetted": 0, "unvetted": 0})
        c["vetted" if d.is_vetted else "unvetted"] += 1
    if not counts:
        print("No study notes yet.")
        return 0
    print(f"{'subject':14} {'vetted':>7} {'unvetted':>9}")
    for subj in sorted(counts):
        c = counts[subj]
        print(f"{subj:14} {c['vetted']:>7} {c['unvetted']:>9}")
    return 0


def cmd_list(_args) -> int:
    n = 0
    for d in _docs():
        if not d.is_vetted and d.path is not None:
            print(d.path.relative_to(REPO_ROOT))
            n += 1
    print(f"\n{n} unvetted file(s).")
    return 0


def cmd_lint(_args) -> int:
    problems: list[str] = []
    for d in _docs():
        rel = d.path.relative_to(REPO_ROOT) if d.path else "<?>"
        tags = d.meta.get("tags", []) or []
        if not d.is_vetted and REVIEW_TAG in tags:
            problems.append(f"{rel}: unvetted but carries the #{REVIEW_TAG} review tag")
        if not str(d.meta.get("source", "")).strip() and not str(d.meta.get("source_file", "")).strip():
            problems.append(f"{rel}: missing source / source_file")
        if d.meta.get("status") not in {"vetted", "unvetted"}:
            problems.append(f"{rel}: invalid status {d.meta.get('status')!r}")
        if d.is_vetted and not str(d.meta.get("vetted_by", "")).strip():
            problems.append(f"{rel}: vetted but no vetted_by")
    if problems:
        print("LINT FAILED:")
        for prob in problems:
            print(f"  - {prob}")
        return 1
    print("lint OK")
    return 0


def cmd_approve(args) -> int:
    path = Path(args.file).resolve()
    if not path.exists():
        print(f"not found: {path}")
        return 1
    d = fm.load(path)
    d.meta["status"] = "vetted"
    d.meta["vetted_by"] = args.by or os.environ.get("USERNAME") or os.environ.get("USER") or "unknown"
    d.meta["vetted_on"] = dt.date.today().isoformat()
    tags = [t for t in (d.meta.get("tags", []) or []) if t != UNVETTED_TAG]
    if REVIEW_TAG not in tags:
        tags.append(REVIEW_TAG)
    d.meta["tags"] = tags
    path.write_text(fm.dumps(d), encoding="utf-8")
    print(f"approved -> {path.relative_to(REPO_ROOT)} (status=vetted, +#{REVIEW_TAG})")
    print("Reminder: only do this AFTER verifying every item against the source.")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Vetting tools for the study vault.")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("list")
    sub.add_parser("lint")
    ap = sub.add_parser("approve")
    ap.add_argument("file")
    ap.add_argument("--by", default=None)
    args = p.parse_args(argv)
    handlers = {"status": cmd_status, "list": cmd_list, "lint": cmd_lint, "approve": cmd_approve}
    return handlers[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
