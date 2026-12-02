"""The split-brain lab: a directory of replicas and a scripted scenario. Finished plumbing.

``twinlog lab seed .twinlog`` creates three replicas and plays a scenario that
exercises every rule at once: two devices edit offline (one of them the same
cell), an agent proposes changes, a row is deleted on one side while edited on
the other. It needs the clock (Phase 1) to stamp anything; until then it stops
at the first write and says which stub it waits for.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from twinlog.replica import Replica
from twinlog.store import Store

LAB = {"laptop": 1, "phone": 2, "desk": 3}
"""Replica name -> node id."""


def open_lab(directory: Path, *, read_only: bool = False) -> dict[str, Replica]:
    """Every ``*.db`` replica in ``directory``, by name."""
    replicas: dict[str, Replica] = {}
    for path in sorted(directory.glob("*.db")):
        replicas[path.stem] = Replica(Store(path, read_only=read_only))
    return replicas


def create_lab(directory: Path) -> dict[str, Replica]:
    replicas: dict[str, Replica] = {}
    for name, node in LAB.items():
        store = Store(directory / f"{name}.db")
        store.init_replica(node, name)
        replicas[name] = Replica(store, now_ms=_scripted_clock(node))
    return replicas


def _scripted_clock(node: int) -> Callable[[], int]:
    """A deterministic physical clock per replica: 1 s per call, node 2 runs 400 ms fast."""
    t = 1_767_225_600_000 + (400 if node == 2 else 0)  # 2026-01-01T00:00Z

    def now() -> int:
        nonlocal t
        t += 1_000
        return t

    return now


def seed(directory: Path) -> dict[str, Replica]:
    """Create the lab and play the scenario. Raises a stub error at the first unbuilt piece."""
    lab = create_lab(directory)
    laptop, phone = lab["laptop"], lab["phone"]

    laptop.set("tasks", "t1", "title", "Draft sync spec", actor="laptop")
    laptop.set("tasks", "t1", "due", "2026-01-09", actor="laptop")
    laptop.set("tasks", "t2", "title", "Book venue", actor="laptop")

    # Partitioned: each side writes without seeing the other.
    phone.set("tasks", "t1", "title", "Draft the sync spec", actor="phone")  # same cell as laptop
    phone.set("tasks", "t2", "owner", "sam", actor="phone")  # a column the laptop never wrote
    laptop.delete("tasks", "t2", actor="laptop")  # delete wins over phone's concurrent edit

    # An agent on the laptop proposes edits. They stay in the laptop's quarantine log.
    laptop.set("tasks", "t1", "due", "2026-01-07", actor="agent:planner")
    laptop.set("tasks", "t3", "title", "Email the venue shortlist", actor="agent:planner")
    return lab


# Links between replicas -------------------------------------------------------
# A cut link only stops the lab's own sync button and `twinlog sync` from the lab page; it is how
# the split-brain lab models a network partition. Stored next to the replicas, one file.

LINKS_FILE = ".links.json"


def _pair(a: str, b: str) -> str:
    return "|".join(sorted((a, b)))


def read_links(directory: Path) -> dict[str, bool]:
    """``{"laptop|phone": True, ...}`` for every pair; True (the default) means connected."""
    names = sorted(p.stem for p in directory.glob("*.db"))
    path = directory / LINKS_FILE
    saved = json.loads(path.read_text()) if path.exists() else {}
    return {
        _pair(a, b): bool(saved.get(_pair(a, b), True))
        for i, a in enumerate(names)
        for b in names[i + 1 :]
    }


def set_link(directory: Path, a: str, b: str, connected: bool) -> dict[str, bool]:
    links = read_links(directory)
    key = _pair(a, b)
    if key not in links:
        raise KeyError(key)
    links[key] = connected
    (directory / LINKS_FILE).write_text(json.dumps(links, indent=2, sort_keys=True))
    return links


def is_connected(directory: Path, a: str, b: str) -> bool:
    return read_links(directory).get(_pair(a, b), False)
