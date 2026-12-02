"""One replica: local writes and reads over a :class:`~twinlog.store.Store`. Finished glue.

Every write is one transaction: tick the clock, allocate an op id, append the
op, persist the clock. Whether the op lands in the committed log or the
quarantine log depends only on who wrote it.
"""

from __future__ import annotations

from collections.abc import Callable

from twinlog import clock, fold
from twinlog.model import CellChange, Hlc, Op, Rows, Scalar
from twinlog.store import Store

AGENT_PREFIX = "agent:"


def is_agent(actor: str) -> bool:
    return actor.startswith(AGENT_PREFIX)


class Replica:
    def __init__(self, store: Store, *, now_ms: Callable[[], int] | None = None) -> None:
        self.store = store
        self._now = now_ms or clock.now_ms

    @property
    def node(self) -> int:
        return self.store.node

    @property
    def name(self) -> str:
        return self.store.name

    def stamp(self) -> Hlc:
        """Tick the clock and persist it. Call inside a transaction."""
        hlc = clock.tick(self.node, self.store.last_hlc(), self._now())
        self.store.save_last_hlc(hlc)
        return hlc

    def observe(self, remote: Hlc) -> Hlc:
        """Merge a remote timestamp into the clock and persist it. Call inside a transaction."""
        hlc = clock.receive(self.node, self.store.last_hlc(), remote, self._now())
        self.store.save_last_hlc(hlc)
        return hlc

    def _write(self, actor: str, table: str, row_id: str, **fields: object) -> Op:
        with self.store.transaction():
            op = Op(
                op_id=self.store.next_op_id(),
                hlc=self.stamp(),
                actor=actor,
                table=table,
                row_id=row_id,
                **fields,  # type: ignore[arg-type]
            )
            if is_agent(actor):
                self.store.append_quarantined(op)
            else:
                self.store.append_committed(op)
        return op

    def set(self, table: str, row_id: str, column: str, value: Scalar, *, actor: str) -> Op:
        return self._write(actor, table, row_id, kind="set", column=column, value=value)

    def delete(self, table: str, row_id: str, *, actor: str) -> Op:
        return self._write(actor, table, row_id, kind="delete")

    # Reads -------------------------------------------------------------------

    def state(self, at: Hlc | None = None) -> Rows:
        ops = self.store.committed()
        return fold.fold(ops) if at is None else fold.state_at(ops, at)

    def pending(self) -> list[CellChange]:
        return fold.shadow(self.store.committed(), self.store.quarantined(pending_only=True))
