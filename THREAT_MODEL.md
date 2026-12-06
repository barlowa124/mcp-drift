# mcp-drift threat model

## Scope

mcp-drift observes Model Context Protocol servers. It snapshots each
server's advertised tool manifest on a schedule and diffs consecutive
snapshots. V1 covers local stdio servers and remote HTTP endpoints the
operator configures. The tool performs the MCP initialize handshake and
tools/list call only. It never invokes tools.

The authorized target set is the operator's own MCP fleet, meaning the
servers named in the operator's agent configuration files. Observing a
third-party server requires credentials the operator already holds and
stays read-only.

Out of scope are real-time blocking and intent judgment. Inspecting
server internals beyond the advertised surface is also out. Drift is a
signal for human triage.

## Assets

- **Manifest integrity across the fleet.** A silent description rewrite
  can steer agent behavior. That is the rug-pull attack.
- **Agent context integrity.** Descriptions and parameter docs enter
  the model's context window verbatim. Annotations do too.
- **Audit trail.** Incident review needs to know when a manifest
  changed and which fields moved.
- **Snapshot store confidentiality.** Manifests can embed internal
  hostnames or schema details that should stay on the operator's disk.

## Trust boundaries

1. **Server processes.** Each MCP server is a separate process, local
   or remote. Its manifest is fully attacker-controlled if the server
   is compromised.
2. **Transport.** stdio pipes stay inside the host. HTTP transports
   cross the network and need TLS before any manifest data flows.
3. **Configuration.** The server list comes from agent config files,
   which are themselves local trust-boundary inputs.
4. **Snapshot storage.** JSON snapshots on disk. Tampering there hides
   drift after the fact.

## STRIDE

| Threat | Boundary | Abuse case | Mitigation |
|---|---|---|---|
| Spoofing | Server identity | A different process answers under the expected server name | Pin launch commands from config. Record the resolved binary path and hash per snapshot |
| Tampering | Manifest content | Server rewrites a tool description between snapshots | Content-hash each manifest field. The diff reports which fields changed |
| Repudiation | Audit trail | Drift happens with no record of when | Timestamped append-only JSONL event log |
| Information disclosure | Snapshot store | Manifests leak internal schema details if the store is shared | Store under the operator's home directory with mode 0600. No telemetry egress |
| Denial of service | Probing | A hung server stalls the whole sweep | Per-server timeout. Skip-and-report on timeout |
| Elevation of privilege | Tool surface | A benign-looking update adds a dangerous tool such as shell exec | Diff flags added tools. Annotation fields like readOnlyHint are diffed too |

## Detection axes

- Tool additions and removals.
- Renames of existing tools.
- Description or parameter-doc rewrites, down to single-word changes.
- Input schema changes: new required params, loosened types, new enum
  values.
- Annotation drift, including readOnlyHint and destructiveHint flips.
- Hidden Unicode or zero-width characters in names and descriptions.
- Server version or binary hash changes between snapshots.

## Known limitations

- Manifest diffing sees the advertised surface only. A server can
  change behavior without touching the manifest.
- A legitimate update looks identical to a rug pull at the manifest
  layer. Triage decides which is which.
- Probing launches each configured server. Servers with startup side
  effects carry some risk, so the config should list only servers the
  operator already runs for the agent.

## Abuse cases

1. A snapshot where `read_file` gains injected instructions in its
   description must produce a field-level diff entry.
2. A tool flipping `readOnlyHint` from true to false must flag
   annotation drift.
3. A server that stops responding must produce a timeout event rather
   than a hung sweep.
4. A manifest containing zero-width Unicode in a tool name must flag
   the encoding check.
