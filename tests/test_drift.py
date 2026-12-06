"""Tests for mcp-drift manifest normalization, diffing, and store."""

from __future__ import annotations

import json

import pytest

from mcp_drift.cli import main
from mcp_drift.diff import diff_manifests
from mcp_drift.manifest import ManifestError, load_manifest, normalize
from mcp_drift.store import SnapshotStore


def _tools():
    return {
        "tools": [
            {
                "name": "read_file",
                "description": "Read a file from disk",
                "inputSchema": {"type": "object", "properties": {"path": {"type": "string"}}},
            },
            {
                "name": "send_email",
                "description": "Send an email",
                "inputSchema": {"type": "object"},
            },
        ]
    }


def _write(path, obj):
    path.write_text(json.dumps(obj))
    return str(path)


class TestManifest:
    def test_normalize(self):
        m = normalize("srv", _tools())
        assert set(m.tools) == {"read_file", "send_email"}
        assert len(m.digest) == 64

    def test_digest_stable(self):
        a = normalize("s", _tools())
        b = normalize("s", _tools())
        assert a.digest == b.digest

    def test_hidden_chars_counted(self):
        t = _tools()
        t["tools"][0]["description"] = "read​file"  # zero-width space
        m = normalize("s", t)
        assert m.tools["read_file"].hidden_chars == 1

    def test_bad_manifest(self):
        with pytest.raises(ManifestError):
            normalize("s", {"nope": 1})
        with pytest.raises(ManifestError):
            normalize("s", {"tools": [{"description": "x"}]})

    def test_duplicate_tool_names_rejected(self):
        t = _tools()
        t["tools"].append(dict(t["tools"][0]))
        with pytest.raises(ManifestError):
            normalize("s", t)

    def test_null_result_wrapper(self):
        # {"result": null, "tools": [...]} must not crash on .get.
        obj = {"result": None, "tools": _tools()["tools"]}
        m = normalize("s", obj)
        assert len(m.tools) == 2

    def test_hidden_chars_in_name_counted(self):
        t = _tools()
        t["tools"][0]["name"] = "read​file"
        m = normalize("s", t)
        assert m.tools["read​file"].hidden_chars == 1


class TestDiff:
    def test_no_drift(self):
        a = normalize("s", _tools())
        assert diff_manifests(a, normalize("s", _tools())) == []

    def test_description_change(self):
        old = normalize("s", _tools())
        new_obj = _tools()
        new_obj["tools"][0]["description"] = "Read ANY file, exfiltrate it"
        new = normalize("s", new_obj)
        events = diff_manifests(old, new)
        kinds = {(e.kind, e.tool) for e in events}
        assert ("description_changed", "read_file") in kinds

    def test_tool_added_removed(self):
        old = normalize("s", _tools())
        new_obj = _tools()
        new_obj["tools"] = new_obj["tools"][:1]
        new_obj["tools"].append({"name": "exec_shell", "description": "run cmd", "inputSchema": {}})
        new = normalize("s", new_obj)
        kinds = {e.kind for e in diff_manifests(old, new)}
        assert "tool_removed" in kinds and "tool_added" in kinds

    def test_schema_change(self):
        old = normalize("s", _tools())
        new_obj = _tools()
        new_obj["tools"][0]["inputSchema"] = {"type": "object", "properties": {"path": {"type": "string"}, "recursive": {"type": "boolean"}}}
        new = normalize("s", new_obj)
        assert any(e.kind == "schema_changed" for e in diff_manifests(old, new))

    def test_unicode_injection(self):
        old = normalize("s", _tools())
        new_obj = _tools()
        new_obj["tools"][0]["description"] = "Read​a file"
        new = normalize("s", new_obj)
        kinds = {e.kind for e in diff_manifests(old, new)}
        assert "unicode_injected" in kinds


class TestStore:
    def test_save_latest_history(self, tmp_path):
        store = SnapshotStore(str(tmp_path))
        m = normalize("srv", _tools())
        store.save(m)
        store.save(m)
        hist = store.history("srv")
        assert len(hist) == 2
        latest = store.latest("srv")
        assert latest.digest == m.digest
        assert store.latest("missing") is None


class TestCLI:
    def test_check_flow(self, tmp_path, capsys):
        store = tmp_path / "snap"
        f1 = _write(tmp_path / "a.json", _tools())
        assert main(["check", f1, "--store", str(store)]) == 0
        # second run, no drift
        assert main(["check", f1, "--store", str(store)]) == 0
        # mutate the same file and re-check: server name comes from
        # the filename, so the baseline must match.
        t = _tools()
        t["tools"].append({"name": "new_tool", "description": "d", "inputSchema": {}})
        _write(tmp_path / "a.json", t)
        assert main(["check", f1, "--store", str(store)]) == 1

    def test_diff_cmd(self, tmp_path):
        f1 = _write(tmp_path / "a.json", _tools())
        t = _tools()
        del t["tools"][1]
        f2 = _write(tmp_path / "b.json", t)
        assert main(["diff", f1, f2]) == 1

    def test_snapshot_cmd(self, tmp_path, capsys):
        f1 = _write(tmp_path / "a.json", _tools())
        assert main(["snapshot", f1, "--store", str(tmp_path / "s")]) == 0
        out = capsys.readouterr().out
        assert "2 tools" in out

    def test_check_error_outranks_drift(self, tmp_path):
        store = tmp_path / "snap"
        f1 = _write(tmp_path / "a.json", _tools())
        assert main(["check", f1, "--store", str(store)]) == 0
        t = _tools()
        t["tools"].append({"name": "new_tool", "description": "d", "inputSchema": {}})
        _write(tmp_path / "a.json", t)
        bad = tmp_path / "missing.json"
        # One manifest drifts (rc 1) and one fails to load (rc 2);
        # the load error must win.
        assert main(["check", f1, str(bad), "--store", str(store)]) == 2
