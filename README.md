# twinlog

**A local-first sync engine: an append-only causal log, Hybrid Logical Clocks, and a quarantined lane for AI edits.**

Every device keeps its own SQLite replica and works offline. Each edit is a single immutable entry in a log, stamped
with a Hybrid Logical Clock. Replicas exchange the entries the other is missing, found by comparing Merkle trees, and
every replica folds the same set of entries into the same rows, in any order. Edits by an AI agent go into a separate
quarantine log. That log never syncs, and an agent's edit only reaches the shared log when a person approves it.

```
 laptop replica                     phone replica                     desk replica
 ┌───────────────────────┐          ┌───────────────────────┐          ┌──────────────┐
 │ committed log ────────┼──────────┼─▶ committed log ──────┼──────────┼─▶ committed  │
 │   (syncs)             │◀─────────┼── Merkle diff, ops    │◀─────────┼──            │
 │ quarantine log        │          │                       │          │              │
 │   (agent:*, local)    │          └───────────────────────┘          └──────────────┘
 │ reviews               │
 └──────────┬────────────┘
            │ fold: last writer wins per cell, delete wins per row
            ▼
          rows ─▶ time travel (fold of the prefix up to any timestamp) ─▶ lab page
```

**Status.** The storage, replica plumbing, CLI, local API, lab page, tests and CI are complete. The engine (clock,
Merkle tree, fold, review and sync) is being written by hand as a learning project. Until it exists, the lab page
shows a bundled sample and names the piece it is waiting for.

| Part | State |
|---|---|
| Storage, replica plumbing, CLI, local API, lab page, tests, CI | complete |
| Hybrid Logical Clock (`twinlog_core/src/hlc.rs`) | in progress |
| Fold, time travel, shadow view (`twinlog/fold.py`) | in progress |
| Quarantine review (`twinlog/review.py`) | in progress |
| Merkle tree (`twinlog_core/src/merkle.rs`) and sync (`twinlog/sync.py`) | in progress |
| Convergence chaos tests, network transport | planned |

## The rules

| Rule | What it means |
|---|---|
| Append-only | No entry is ever updated or deleted. Approval appends a new entry; it does not edit the old one. |
| Last writer wins, per cell | For each `(table, row, column)` the entry with the greatest timestamp wins. Edits to different columns of one row never collide. |
| Delete wins | A deleted row stays deleted, whatever was written to it before or after. |
| Order-free | Any permutation of the same entries, with any duplicates, folds to the same rows. |
| Quarantine never syncs | An entry by `agent:<name>` lands in the quarantine log. Approving it appends a new committed entry stamped now, by the reviewer, with `derived_from` naming the agent's entry. |
| Bounded skew | A remote timestamp more than 60 s ahead of local time is rejected, so one bad clock cannot pin every future timestamp. |

## Quick start

```bash
uv venv --python 3.13 .venv && source .venv/bin/activate
uv pip install -e '.[dev]'          # maturin builds the Rust extension
pytest -ra                          # each skip names the stub it waits for
```

After editing Rust: `maturin develop --release`. The scaffold is healthy when these pass, stubs and all:

```bash
cargo clippy --all-targets -- -D warnings && cargo test
ruff check . && pytest -ra
(cd web && npm ci && npm run build) # strict TypeScript, then the lab page into twinlog/ui/static
```

Once the engine is written:

```bash
twinlog lab .twinlog/lab                # three replicas, a partition, an agent, a delete
twinlog sync .twinlog/lab/laptop.db .twinlog/lab/phone.db
twinlog pending -r .twinlog/lab/laptop.db
twinlog approve -r .twinlog/lab/laptop.db 00000001-4 --reviewer you
twinlog state -r .twinlog/lab/laptop.db --at 1767225602400.0000@2
twinlog ui .twinlog/lab                 # http://127.0.0.1:8766
```

## Command line

Standard output carries data only; messages go to standard error. Exit codes: `0` success, `1` a twinlog error
(including a rejected clock, an unknown op, or an unbuilt piece), `2` a usage error.

| Command | Does |
|---|---|
| `twinlog init -r PATH --name N --node ID` | create a replica |
| `twinlog set -r PATH TABLE ROW COLUMN VALUE [--actor A]` | write a cell; `--actor agent:x` quarantines it |
| `twinlog delete -r PATH TABLE ROW [--actor A]` | delete a row |
| `twinlog log -r PATH [--quarantine]` | the log as JSON lines, in timestamp order |
| `twinlog state -r PATH [--at HLC]` | materialized rows, now or at any past timestamp |
| `twinlog pending -r PATH` | what each pending agent edit would change |
| `twinlog approve` / `twinlog reject -r PATH OP_ID --reviewer R` | review an agent edit |
| `twinlog sync A B` | reconcile two replicas |
| `twinlog lab [DIR]` | create the lab and play its scenario |
| `twinlog mcp -r PATH [--agent NAME]` | serve a replica to an AI agent over MCP; every edit it makes is quarantined |
| `twinlog ui [DIR] [--lab]` | serve the lab page; `--lab` lets the page write, sync, cut links and review |

```bash
twinlog log -r .twinlog/lab/laptop.db | jq -r 'select(.actor | startswith("agent:") | not) | .op_id'
```

## Agents over MCP

`twinlog mcp` serves one replica to an AI agent over the Model Context Protocol (stdio). The agent gets four tools:
`twinlog_rows` (read, marked read-only), `twinlog_propose_set` and `twinlog_propose_delete` (written as `agent:<name>`, so
they land in the quarantine log), and `twinlog_my_pending`. It cannot choose its actor or write to the committed log; a
person approves or rejects each edit with `twinlog approve`, `twinlog reject` or the lab page.

```json
{ "mcpServers": { "twinlog": { "command": "twinlog", "args": ["mcp", "-r", ".twinlog/lab/laptop.db", "--agent", "planner"] } } }
```

## Layout

| Path | Holds |
|---|---|
| `twinlog_core/` | The PyO3 crate, imported as `twinlog._core`: `lib.rs` (the finished Python boundary), `hlc.rs`, `merkle.rs`. |
| `twinlog/` | `model.py` (entries, timestamps), `store.py` (SQLite, append-only), `clock.py`, `replica.py` (local writes), `fold.py`, `review.py`, `sync.py`, `lab.py`, `server.py`, `mcp.py`, `cli.py`. |
| `twinlog/ui/static/` | The built lab page. |
| `web/` | The lab page source: React and TypeScript. `src/sample.json` is the bundled sample. |
| `tests/` | Contract tests. A test whose code is not written yet skips itself and names it. |

## Local API

`twinlog ui` serves a read-only JSON API and the lab page from `127.0.0.1:8766`. Every replica is opened in SQLite's
read-only mode; reviews and syncs happen in the CLI. On a loopback host, a request whose `Host` header is not a
loopback name gets 403. An endpoint that needs an unbuilt piece answers 501 with `{"error", "stub"}`, and the page
then shows its sample and says which piece it waits for. The TypeScript shapes are in `web/src/types.ts`.

| Endpoint | Returns |
|---|---|
| `GET /api/status` | `source`, `version`, `replicas` (names) |
| `GET /api/lab` | every replica's committed log, quarantine log and reviews |
| `GET /api/state?replica=&at=` | `rows`, now or at timestamp `at` (`<wall_ms>.<logical>@<node hex>`) |
| `GET /api/shadow?replica=` | `changes`: each pending agent edit as before and after |
| `GET /api/roots` | each replica's Merkle root, hex |

**Lab mode.** `twinlog ui --lab` binds to loopback only and prints a URL with a random session token in its fragment
(`#token=...`). The page then sends the token in an `X-Twinlog-Token` header with each POST; a POST without it, or to a
server started without `--lab`, is refused. `GET /api/lab` then reports `writable: true` and the `links` between
replicas.

| Endpoint (lab mode) | Does |
|---|---|
| `POST /api/lab/write` | `{replica, table, row_id, column, value, actor}`; `actor: "agent:..."` lands in quarantine |
| `POST /api/lab/link` | `{a, b, connected}`: cut or reconnect a pair (stored in `.links.json` beside the replicas) |
| `POST /api/lab/sync` | `{a, b}`: reconcile a pair; 409 while their link is cut |
| `POST /api/lab/review` | `{replica, op_id, verdict: "approve" | "reject", reviewer}` |

## Lab page

Where the replicas disagree, as a matrix: every committed entry any replica holds, in timestamp order, against every
replica, with a dot where a replica has it and a ring where it has not received it yet, and one line that says who is
missing what. Each replica's column heads with its entry count, pending reviews and Merkle root; timestamps read as
clock time (the full HLC on hover). Choosing a replica's column takes you to its history and quarantine below.
Below: the
network, each pair connected or cut (in read-only mode just their states), with Cut, Reconnect and Sync, and a form to write a cell as a person or as an
agent (lab mode); time travel through one replica's log with the rows as they were after each entry; and the
quarantine, each pending agent edit as before and after, with Approve and Reject in lab mode (or the CLI command
otherwise). To change it:
`cd web && npm run dev` (proxies `/api` to a running `twinlog ui`), then `npm run build`.

## Author & License

* **Frendzo Charles Pelagio** — Core Systems Architecture & Engine Implementation
* **License** — Refer to the repository's `LICENSE` file for terms and conditions.
