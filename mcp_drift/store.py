"""JSONL snapshot store with per-server history."""

from __future__ import annotations

import json
import os
import time
from dataclasses import asdict

from .manifest import Manifest


class SnapshotStore:
    def __init__(self, root: str):
        self.root = root
        os.makedirs(root, exist_ok=True)

    def _index_path(self, server: str) -> str:
        safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in server)
        return os.path.join(self.root, f"{safe}.jsonl")

    def save(self, manifest: Manifest) -> str:
        path = self._index_path(manifest.server)
        rec = {
            "ts": time.time(),
            "iso": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "digest": manifest.digest,
            "server": manifest.server,
            "tools": {
                n: asdict(t) for n, t in sorted(manifest.tools.items())
            },
        }
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, sort_keys=True) + "\n")
        return path

    def history(self, server: str) -> list[dict]:
        path = self._index_path(server)
        if not os.path.exists(path):
            return []
        out = []
        with open(path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out

    def latest(self, server: str) -> Manifest | None:
        hist = self.history(server)
        if not hist:
            return None
        rec = hist[-1]
        from .manifest import ToolEntry

        m = Manifest(server=server)
        for name, t in rec["tools"].items():
            m.tools[name] = ToolEntry(**t)
        return m
