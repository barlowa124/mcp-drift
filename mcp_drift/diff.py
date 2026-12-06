"""Diff two manifests into drift events."""

from __future__ import annotations

from dataclasses import dataclass

from .manifest import Manifest


@dataclass
class DriftEvent:
    kind: str
    tool: str
    detail: str

    def to_dict(self) -> dict:
        return {"kind": self.kind, "tool": self.tool, "detail": self.detail}


def diff_manifests(old: Manifest, new: Manifest) -> list[DriftEvent]:
    events: list[DriftEvent] = []
    old_names = set(old.tools)
    new_names = set(new.tools)

    for name in sorted(new_names - old_names):
        events.append(DriftEvent("tool_added", name, "new tool advertised"))
    for name in sorted(old_names - new_names):
        events.append(DriftEvent("tool_removed", name, "tool withdrawn"))

    for name in sorted(old_names & new_names):
        o, n = old.tools[name], new.tools[name]
        if o.description_sha256 != n.description_sha256:
            detail = "description rewritten"
            if n.hidden_chars > o.hidden_chars:
                detail += f" (+{n.hidden_chars - o.hidden_chars} hidden chars)"
            events.append(DriftEvent("description_changed", name, detail))
        if o.schema_sha256 != n.schema_sha256:
            events.append(
                DriftEvent("schema_changed", name, "inputSchema modified")
            )
        if n.hidden_chars > 0 and o.hidden_chars == 0:
            events.append(
                DriftEvent(
                    "unicode_injected",
                    name,
                    f"{n.hidden_chars} invisible chars in description",
                )
            )

    if old.digest != new.digest and not events:
        events.append(
            DriftEvent("manifest_changed", "*", "digest differs")
        )
    return events
