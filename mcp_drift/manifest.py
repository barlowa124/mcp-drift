"""Canonical MCP tool-manifest normalization and hashing."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field

# UTF-8 invisible codepoints used in description rug pulls.
_HIDDEN_RE = re.compile(
    rb"\xe2\x80[\x8b-\x8f\xaa-\xae]|\xe2\x81\xa0|\xef\xbb\xbf"
)


class ManifestError(Exception):
    pass


@dataclass
class ToolEntry:
    name: str
    description_sha256: str
    schema_sha256: str
    description_len: int
    hidden_chars: int = 0


@dataclass
class Manifest:
    server: str
    tools: dict[str, ToolEntry] = field(default_factory=dict)

    @property
    def digest(self) -> str:
        payload = {
            name: {
                "d": t.description_sha256,
                "s": t.schema_sha256,
                "l": t.description_len,
            }
            for name, t in sorted(self.tools.items())
        }
        blob = json.dumps(payload, sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def _hidden_count(text: str) -> int:
    raw = text.encode("utf-8", "replace")
    return len(_HIDDEN_RE.findall(raw))


def normalize(server: str, obj: object) -> Manifest:
    """Accept a tools/list response body or bare tool list."""
    if isinstance(obj, dict):
        result = obj.get("result") or {}
        tools = obj.get("tools")
        if tools is None and isinstance(result, dict):
            tools = result.get("tools")
    else:
        tools = obj
    if not isinstance(tools, list):
        raise ManifestError("manifest has no tools list")

    manifest = Manifest(server=server)
    for i, tool in enumerate(tools):
        if not isinstance(tool, dict) or "name" not in tool:
            raise ManifestError(f"tool #{i} missing name")
        name = str(tool["name"])
        if name in manifest.tools:
            raise ManifestError(f"duplicate tool name: {name}")
        desc = tool.get("description") or ""
        schema = tool.get("inputSchema") or tool.get("input_schema") or {}
        schema_blob = json.dumps(schema, sort_keys=True)
        # Hidden chars in the tool name are as suspicious as in the
        # description: lookalike names are a known rug-pull vector.
        hidden = _hidden_count(desc) + _hidden_count(name)
        manifest.tools[name] = ToolEntry(
            name=name,
            description_sha256=_sha(desc),
            schema_sha256=_sha(schema_blob),
            description_len=len(desc),
            hidden_chars=hidden,
        )
    return manifest


def load_manifest(path: str, server: str | None = None) -> Manifest:
    with open(path, "r", encoding="utf-8") as fh:
        obj = json.load(fh)
    name = server or path.rsplit("/", 1)[-1].split(".")[0]
    return normalize(name, obj)
