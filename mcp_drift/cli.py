"""mcp-drift command line."""

from __future__ import annotations

import argparse
import json
import sys

from .diff import diff_manifests
from .manifest import load_manifest, ManifestError
from .store import SnapshotStore


def _emit(events) -> int:
    for e in events:
        print(f"{e.kind:20} {e.tool:30} {e.detail}")
    return 1 if events else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="mcp-drift")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("snapshot", help="record a manifest")
    sp.add_argument("manifests", nargs="+")
    sp.add_argument("--store", default="snapshots")

    sp = sub.add_parser("diff", help="diff two manifest files")
    sp.add_argument("old")
    sp.add_argument("new")

    sp = sub.add_parser("check", help="snapshot + diff vs stored baseline")
    sp.add_argument("manifests", nargs="+")
    sp.add_argument("--store", default="snapshots")
    sp.add_argument("--json", metavar="FILE")

    args = ap.parse_args(argv)

    if args.cmd == "snapshot":
        store = SnapshotStore(args.store)
        for path in args.manifests:
            try:
                m = load_manifest(path)
            except (ManifestError, OSError, json.JSONDecodeError) as exc:
                print(f"{path}: {exc}", file=sys.stderr)
                return 2
            store.save(m)
            print(f"{path}: {len(m.tools)} tools, digest {m.digest[:12]}")
        return 0

    if args.cmd == "diff":
        try:
            old = load_manifest(args.old)
            new = load_manifest(args.new)
        except (ManifestError, OSError, json.JSONDecodeError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        return _emit(diff_manifests(old, new))

    # check
    store = SnapshotStore(args.store)
    all_events = []
    report = []
    rc = 0
    for path in args.manifests:
        try:
            m = load_manifest(path)
        except (ManifestError, OSError, json.JSONDecodeError) as exc:
            print(f"{path}: {exc}", file=sys.stderr)
            rc = 2
            continue
        prev = store.latest(m.server)
        events = diff_manifests(prev, m) if prev else []
        store.save(m)
        report.append(
            {
                "server": m.server,
                "tools": len(m.tools),
                "digest": m.digest,
                "baseline": prev.digest if prev else None,
                "events": [e.to_dict() for e in events],
            }
        )
        all_events.extend(events)
        if events:
            rc = 1
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2)
    # Load errors (2) outrank drift findings (1).
    return max(rc, _emit(all_events))


if __name__ == "__main__":
    raise SystemExit(main())
