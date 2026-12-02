"""Shared test helpers."""

from __future__ import annotations

from pathlib import Path

import pytest

from twinlog.errors import stub_name
from twinlog.model import Hlc, Op
from twinlog.replica import Replica
from twinlog.store import Store


def call_or_skip(fn, *args, **kwargs):
    """Call a hand-written function; skip the test if it is still a stub.

    ``pytest -ra`` then lists every skipped test with the stub it waits for.
    The moment a stub is written, its tests run for real. Any other exception,
    including a genuine Rust panic, fails the test.
    """
    try:
        return fn(*args, **kwargs)
    except BaseException as exc:
        stub = stub_name(exc)
        if stub is not None:
            pytest.skip(f"stub: {stub}")
        raise


def op(
    op_id: str,
    wall_ms: int,
    *,
    logical: int = 0,
    node: int = 1,
    table: str = "tasks",
    row_id: str = "t1",
    column: str | None = "title",
    value: object = "x",
    kind: str = "set",
    actor: str = "laptop",
) -> Op:
    """A hand-built op with an explicit timestamp, for tests that need no clock."""
    if kind == "delete":
        column, value = None, None
    return Op(
        op_id=op_id,
        hlc=Hlc(wall_ms, logical, node),
        actor=actor,
        table=table,
        row_id=row_id,
        kind=kind,  # type: ignore[arg-type]
        column=column,
        value=value,  # type: ignore[arg-type]
    )


class FakeClock:
    """A controllable physical clock: ``clock()`` returns ``t`` and advances it by ``step``."""

    def __init__(self, t: int = 1_000_000, step: int = 1) -> None:
        self.t, self.step = t, step

    def __call__(self) -> int:
        self.t += self.step
        return self.t


def replica(tmp_path: Path, name: str, node: int, clock: FakeClock | None = None) -> Replica:
    store = Store(tmp_path / f"{name}.db")
    store.init_replica(node, name)
    return Replica(store, now_ms=clock or FakeClock())
