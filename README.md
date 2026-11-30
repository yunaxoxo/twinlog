# drift

**Local-First Relational Sync Engine, Causal Mutation Log & AI Sandbox Lane**

*Sync offline. Merge deterministically. Quarantine AI edits. Rewind time.*

`drift` is a local-first relational state synchronization engine and time-travel workspace built with **Rust/Python**, **SQLite**, and **MariaDB**. Designed for an era where laptops, phones, and autonomous AI agents all edit data concurrently—often without internet access—`drift` replaces fragile row-overwriting CRUD updates with an **Append-Only Causal Mutation Log** ordered by **Hybrid Logical Clocks (HLC)**.

---

## Why `drift`?

Traditional cloud-first apps freeze without Wi-Fi, let slow networks overwrite concurrent work, or generate messy `"Conflicted Copy"` files. Worse, giving local AI agents direct write access to a synced database risks propagating hallucinated edits across every connected device.

`drift` solves all three problems through **one unified data primitive**—an immutable, column-granular mutation log:

1. **Zero-Latency Local Execution:** Reads and writes execute in `<1ms` against a local SQLite replica on your device, even in airplane mode.
2. **Conflict-Free Column Merging:** Concurrent offline edits from multiple devices merge deterministically per column using Hybrid Logical Clocks—never clobbering unrelated fields.
3. **Quarantined AI Agent Lane:** Local AI agents connect as standard peers over MCP/REST, writing mutations in a `quarantined` state for human diff inspection before broadcasting to other devices.
4. **Causal Time-Travel Replay:** Scrub backward and forward through the exact causal history of your workspace to inspect who changed what and how concurrent branches converged.

---

## Architecture Overview

```text
  [ Laptop Peer ]          [ Phone Peer ]          [ AI Agent (MCP) ]
  (Local SQLite)           (Local SQLite)          (Quarantined Lane)
         │                        │                         │
         └────────────┬───────────┴─────────────────────────┘
                      │  Append-Only Mutation Entries
                      │  (op_id, hlc, actor, col, val, status)
                      ▼
       ┌─────────────────────────────────────────────┐
       │        drift Core Sync & Merge Engine       │
       │  - Hybrid Logical Clock (HLC) Ordering      │
       │  - Column-Level LWW-Element-Set / RGA CRDT  │
       │  - Peer-to-Peer mDNS LAN + MariaDB Hub Sync │
       └──────────────────────┬──────────────────────┘
                              │
              ┌───────────────┴───────────────┐
              ▼                               ▼
     [ MariaDB Central Hub ]        [ Split-Brain Chaos Lab ]
     (Durable Multi-Device          (Live Network Partition &
      Sync & Audit Store)            Merge Visualizer UI)

## Local Development Setup

### Prerequisites
* **Python 3.11+** & **Rust 1.78+** (via `rustup`, for `drift_core`)
* **Docker & Docker Compose** (for the central MariaDB sync hub)

### 1. Clone & Configure
```bash
git clone [https://github.com/yourusername/drift.git](https://github.com/yunaxoxo/drift.git)
cd drift
cp .env.example .env
```

### 2. Start Central MariaDB Hub
```bash
docker compose up -d mariadb
```

### 3. Build Core Engine & Install Dependencies
```bash
python -m venv .venv
source .venv/bin/activate  # Windows (PowerShell): .venv\Scripts\Activate.ps1
pip install maturin pytest hypothesis fastapi uvicorn
maturin develop --release -m drift_core/Cargo.toml
```

### 4. Run Chaos Simulation & Workbench
```bash
# Run deterministic property-based convergence tests (1,000+ random partitions)
pytest

# Launch the Split-Brain Chaos Lab & Local-First Workspace
uvicorn drift.server:app --reload
```

---

## Ecosystem Role (`kuro` · `sift` · `drift`)

* **`kuro`** — Deterministic Compute & O(1) Reverse Execution
* **`sift`** — Zero-Copy `mmap` Hybrid Search & Token-Budgeted Context Packing
* **`drift`** — Local-First Causal State Sync & Quarantined AI Collaboration

---

## Author & License

* **Frendzo Charles Pelagio** — Core Systems Architecture & Engine Implementation
* **License** — Refer to the repository's `LICENSE` file for terms and conditions.
