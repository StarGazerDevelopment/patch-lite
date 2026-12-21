"""CLI for patch-lite (stdlib only)."""
from __future__ import annotations

import argparse
import json
import sys

from patch_lite.patch import PatchError, apply_patch, parse_patch, reverse_patch


def build_parser():
    parser = argparse.ArgumentParser(prog="patch-lite", description="Apply unified diffs.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("apply", help="Apply a patch file")
    p.add_argument("patch")
    p.add_argument("--root", default=".")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--reverse", action="store_true")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("show", help="Show parsed patch summary")
    p.add_argument("patch")
    p.add_argument("--json", action="store_true")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        with open(args.patch, "r", encoding="utf-8") as fh:
            text = fh.read()
        patch = parse_patch(text)
        if args.command == "show":
            summary = [{"old": e["old_path"], "new": e["new_path"],
                        "hunks": len(e["hunks"])} for e in patch]
            if args.json:
                print(json.dumps(summary, indent=2))
            else:
                for s in summary:
                    print(f"{s['old']} -> {s['new']} ({s['hunks']} hunks)")
            return 0
        if args.command == "apply":
            p = reverse_patch(patch) if args.reverse else patch
            result = apply_patch(p, root=args.root, dry_run=args.dry_run, reverse=args.reverse)
            if args.json:
                print(json.dumps(result, indent=2))
            else:
                for f in result["applied"]:
                    print(f"applied: {f}")
                for c in result["created"]:
                    print(f"created: {c}")
                for d in result["deleted"]:
                    print(f"deleted: {d}")
                for fail in result["failed"]:
                    print(f"FAILED: {fail['file']}: {fail['reason']}", file=sys.stderr)
            return 0 if not result["failed"] else 1
    except (PatchError, OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
