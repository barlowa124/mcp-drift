# mcp-drift

Fleet-wide drift watcher for Model Context Protocol servers. It
snapshots each configured server's tool manifest on a schedule.
Consecutive snapshots get diffed. Added tools and rewritten
descriptions surface as events. Schema changes and annotation flips do
too. Hidden Unicode gets flagged separately.

The target set is the operator's own MCP fleet. See THREAT_MODEL.md for
scope and attacker model.

## Status

Early. The manifest diff engine and event log are implemented with
tests. The snapshot store is also done. The stdio prober and remote
HTTP prober are scaffolded.

## Layout

```
mcpdrift/
  manifest.py canonical manifest model and hashing
  diff.py field-level diff between two snapshots
  store.py snapshot persistence and JSONL event log
  probe_stdio.py launch a server, run initialize + tools/list
  probe_http.py same over streamable-HTTP transport
  cli.py `mcp-drift snapshot|diff|watch`
tests/ pytest suite
data/ (gitignored) snapshot store
```

## Usage

```
mcp-drift snapshot --config ~/.config/opencode/opencode.json
mcp-drift diff --server gmail-mcp
mcp-drift watch --interval 3600
```

## Events

Each event records the server name and the snapshot timestamps. It
also records which field changed and which rule fired. Encoding
anomalies get their own event type so they are never buried in ordinary
diffs.
