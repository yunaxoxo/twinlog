"""The data twinlog is made of. Finished; every other module builds on these shapes.

An :class:`Op` is one immutable entry of a log. There are two logs per replica:

* the **committed log**, which syncs to every peer, and
* the **quarantine log**, local to the replica the agent wrote to, which never syncs.

Approving a quarantined op appends a *new* committed op (fresh timestamp,
``derived_from`` set to the quarantined op's id). Nothing in either log is ever
updated or deleted.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Literal, NamedTuple

Scalar = str | int | float | bool | None
"""A cell value: a JSON scalar."""

OpKind = Literal["set", "delete"]
Verdict = Literal["approve", "reject"]

DELETED = "__deleted__"
"""Pseudo-column under which a row delete is ordered against the row's writes."""


class Hlc(NamedTuple):
    """A Hybrid Logical Clock timestamp. Tuple order is the total order."""

    wall_ms: int
    logical: int
    node: int

    def __str__(self) -> str:
        return f"{self.wall_ms}.{self.logical:04d}@{self.node:x}"


@dataclass(frozen=True)
class Op:
    """One log entry.

    ``kind == "set"`` writes ``value`` into ``column`` of ``(table, row_id)``.
    ``kind == "delete"`` removes the row; ``column`` and ``value`` are ``None``.
    """

    op_id: str
    """Unique and stable: ``"<node hex>-<per-node sequence>"``."""
    hlc: Hlc
    actor: str
    """Who wrote it: a device name, or ``"agent:<name>"`` for an AI agent."""
    table: str
    row_id: str
    kind: OpKind
    column: str | None = None
    value: Scalar = None
    derived_from: str | None = None
    """For a committed op made by approving a quarantined one: that op's id."""

    def to_json(self) -> dict[str, object]:
        data = asdict(self)
        data["hlc"] = list(self.hlc)
        return data

    @classmethod
    def from_json(cls, data: dict[str, object]) -> Op:
        fields = dict(data)
        wall_ms, logical, node = fields.pop("hlc")  # type: ignore[misc]
        return cls(hlc=Hlc(int(wall_ms), int(logical), int(node)), **fields)  # type: ignore[arg-type]

    def line(self) -> str:
        """One JSON line, keys sorted, for ``twinlog log --jsonl``."""
        return json.dumps(self.to_json(), sort_keys=True, separators=(",", ":"))


@dataclass(frozen=True)
class Review:
    """A human's verdict on one quarantined op. Local; never syncs."""

    op_id: str
    verdict: Verdict
    reviewer: str
    at: Hlc
    committed_op_id: str | None = None
    """The committed op an approval produced; ``None`` for a rejection."""


Rows = dict[str, dict[str, dict[str, Scalar]]]
"""Materialized state: ``rows[table][row_id][column] = value``."""


@dataclass(frozen=True)
class CellChange:
    """One cell of the shadow view: what a pending agent op would change."""

    op_id: str
    actor: str
    table: str
    row_id: str
    column: str | None
    """``None`` when the op deletes the row."""
    before: Scalar
    after: Scalar
    deletes_row: bool = False
