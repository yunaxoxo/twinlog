"""SQLite storage for one replica's logs. Finished plumbing: append and read, nothing else.

No ``UPDATE`` or ``DELETE`` statement touches ``committed``, ``quarantine`` or
``reviews``, and none may be added: the logs are append-only. Only the
``replica`` key-value table (node id, clock, sequence counter) is updated.
Ordering, merging and materializing are not storage concerns; they live in :mod:`twinlog.fold`.

The schema is deliberately plain. Which indexes the fold and the sync
protocol need is a decision you make once you know their access patterns.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

from twinlog.model import Hlc, Op, Review

SCHEMA = """
CREATE TABLE IF NOT EXISTS replica (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS committed (
    op_id        TEXT PRIMARY KEY,
    wall_ms      INTEGER NOT NULL,
    logical      INTEGER NOT NULL,
    node         INTEGER NOT NULL,
    actor        TEXT NOT NULL,
    tbl          TEXT NOT NULL,
    row_id       TEXT NOT NULL,
    kind         TEXT NOT NULL CHECK (kind IN ('set', 'delete')),
    col          TEXT,
    value        TEXT,
    derived_from TEXT
);
CREATE TABLE IF NOT EXISTS quarantine (
    op_id   TEXT PRIMARY KEY,
    wall_ms INTEGER NOT NULL,
    logical INTEGER NOT NULL,
    node    INTEGER NOT NULL,
    actor   TEXT NOT NULL,
    tbl     TEXT NOT NULL,
    row_id  TEXT NOT NULL,
    kind    TEXT NOT NULL CHECK (kind IN ('set', 'delete')),
    col     TEXT,
    value   TEXT
);
CREATE TABLE IF NOT EXISTS reviews (
    op_id           TEXT PRIMARY KEY REFERENCES quarantine(op_id),
    verdict         TEXT NOT NULL CHECK (verdict IN ('approve', 'reject')),
    reviewer        TEXT NOT NULL,
    wall_ms         INTEGER NOT NULL,
    logical         INTEGER NOT NULL,
    node            INTEGER NOT NULL,
    committed_op_id TEXT
);
"""

_OP_COLUMNS = "op_id, wall_ms, logical, node, actor, tbl, row_id, kind, col, value"


def _row_to_op(row: sqlite3.Row, derived: bool) -> Op:
    return Op(
        op_id=row["op_id"],
        hlc=Hlc(row["wall_ms"], row["logical"], row["node"]),
        actor=row["actor"],
        table=row["tbl"],
        row_id=row["row_id"],
        kind=row["kind"],
        column=row["col"],
        value=None if row["value"] is None else json.loads(row["value"]),
        derived_from=row["derived_from"] if derived else None,
    )


def _op_params(op: Op) -> tuple[object, ...]:
    value = None if op.kind == "delete" else json.dumps(op.value)
    return (op.op_id, *op.hlc, op.actor, op.table, op.row_id, op.kind, op.column, value)


class Store:
    """One replica on disk: its node id, its clock's last timestamp, and its logs."""

    def __init__(self, path: Path | str, *, read_only: bool = False) -> None:
        self.path = Path(path)
        if read_only:
            uri = f"file:{self.path}?mode=ro"
            self.db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        else:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(self.path)
            self.db.executescript(SCHEMA)
        self.db.row_factory = sqlite3.Row

    def close(self) -> None:
        self.db.close()

    @contextmanager
    def transaction(self) -> Generator[None]:
        """Everything inside commits together or not at all."""
        with self.db:
            yield

    # Replica identity and clock --------------------------------------------

    def init_replica(self, node: int, name: str) -> None:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO replica VALUES ('node', ?)", (str(node),))
            self.db.execute("INSERT OR IGNORE INTO replica VALUES ('name', ?)", (name,))
            self.db.execute(
                "INSERT OR IGNORE INTO replica VALUES ('last_hlc', ?)", ("0,0," + str(node),)
            )
            self.db.execute("INSERT OR IGNORE INTO replica VALUES ('next_seq', '0')")

    def _get(self, key: str) -> str:
        row = self.db.execute("SELECT value FROM replica WHERE key = ?", (key,)).fetchone()
        if row is None:
            raise KeyError(f"replica not initialised ({key}); run `twinlog init`")
        return row["value"]

    def _set(self, key: str, value: str) -> None:
        self.db.execute("UPDATE replica SET value = ? WHERE key = ?", (value, key))

    @property
    def node(self) -> int:
        return int(self._get("node"))

    @property
    def name(self) -> str:
        return self._get("name")

    def last_hlc(self) -> Hlc:
        wall_ms, logical, node = self._get("last_hlc").split(",")
        return Hlc(int(wall_ms), int(logical), int(node))

    def save_last_hlc(self, hlc: Hlc) -> None:
        """Persist the clock. Call inside the transaction that appends the op it stamped."""
        self._set("last_hlc", ",".join(map(str, hlc)))

    def next_op_id(self) -> str:
        """Allocate ``"<node hex>-<seq>"``. Call inside the transaction that uses it."""
        seq = int(self._get("next_seq"))
        self._set("next_seq", str(seq + 1))
        return f"{self.node:08x}-{seq}"

    # Logs --------------------------------------------------------------------

    def append_committed(self, op: Op) -> bool:
        """Append one op. Returns False if the op id is already present (a duplicate delivery)."""
        cur = self.db.execute(
            f"INSERT OR IGNORE INTO committed ({_OP_COLUMNS}, derived_from) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (*_op_params(op), op.derived_from),
        )
        return cur.rowcount == 1

    def append_quarantined(self, op: Op) -> None:
        self.db.execute(
            f"INSERT INTO quarantine ({_OP_COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            _op_params(op),
        )

    def append_review(self, review: Review) -> None:
        self.db.execute(
            "INSERT INTO reviews VALUES (?, ?, ?, ?, ?, ?, ?)",
            (review.op_id, review.verdict, review.reviewer, *review.at, review.committed_op_id),
        )

    def committed(self) -> list[Op]:
        """Every committed op, in no promised order (ordering is the fold's job)."""
        rows = self.db.execute(f"SELECT {_OP_COLUMNS}, derived_from FROM committed")
        return [_row_to_op(r, derived=True) for r in rows]

    def committed_ids(self) -> set[str]:
        return {r["op_id"] for r in self.db.execute("SELECT op_id FROM committed")}

    def quarantined(self, *, pending_only: bool = False) -> list[Op]:
        sql = f"SELECT {_OP_COLUMNS} FROM quarantine"
        if pending_only:
            sql += " WHERE op_id NOT IN (SELECT op_id FROM reviews)"
        return [_row_to_op(r, derived=False) for r in self.db.execute(sql)]

    def quarantined_op(self, op_id: str) -> Op | None:
        row = self.db.execute(
            f"SELECT {_OP_COLUMNS} FROM quarantine WHERE op_id = ?", (op_id,)
        ).fetchone()
        return None if row is None else _row_to_op(row, derived=False)

    def reviews(self) -> list[Review]:
        rows = self.db.execute("SELECT * FROM reviews")
        return [
            Review(
                op_id=r["op_id"],
                verdict=r["verdict"],
                reviewer=r["reviewer"],
                at=Hlc(r["wall_ms"], r["logical"], r["node"]),
                committed_op_id=r["committed_op_id"],
            )
            for r in rows
        ]
