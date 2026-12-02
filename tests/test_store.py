"""Storage plumbing (finished code): these run from day one."""

from __future__ import annotations

import re
from pathlib import Path

from tests.helpers import op
from twinlog import store as store_module
from twinlog.model import Hlc, Op, Review
from twinlog.store import Store


def make(tmp_path: Path) -> Store:
    s = Store(tmp_path / "r.db")
    s.init_replica(7, "laptop")
    return s


def test_replica_identity(tmp_path: Path) -> None:
    s = make(tmp_path)
    assert (s.node, s.name) == (7, "laptop")
    assert s.last_hlc() == Hlc(0, 0, 7)
    with s.transaction():
        assert s.next_op_id() == "00000007-0"
        assert s.next_op_id() == "00000007-1"


def test_duplicate_delivery_is_ignored(tmp_path: Path) -> None:
    s = make(tmp_path)
    o = op("a-0", 10)
    with s.transaction():
        assert s.append_committed(o) is True
        assert s.append_committed(o) is False
    assert s.committed() == [o]


def test_values_round_trip(tmp_path: Path) -> None:
    s = make(tmp_path)
    ops = [op(f"a-{i}", i, value=v) for i, v in enumerate(["s", 3, 2.5, True, None])]
    ops.append(op("a-9", 9, kind="delete"))
    with s.transaction():
        for o in ops:
            s.append_committed(o)
    assert sorted(s.committed(), key=lambda o: o.op_id) == sorted(ops, key=lambda o: o.op_id)


def test_pending_excludes_reviewed(tmp_path: Path) -> None:
    s = make(tmp_path)
    a, b = op("q-0", 1, actor="agent:x"), op("q-1", 2, actor="agent:x")
    with s.transaction():
        s.append_quarantined(a)
        s.append_quarantined(b)
        s.append_review(Review("q-0", "reject", "me", Hlc(3, 0, 7)))
    assert s.quarantined(pending_only=True) == [b]
    assert len(s.quarantined()) == 2
    assert s.committed() == []


def test_op_json_round_trip() -> None:
    o = Op("a-1", Hlc(5, 2, 9), "phone", "tasks", "t1", "set", "due", "2026-01-09", "q-3")
    assert Op.from_json(o.to_json()) == o


def test_logs_are_never_updated_or_deleted() -> None:
    source = Path(store_module.__file__).read_text()
    for statement in re.findall(r"(?:UPDATE|DELETE FROM)\s+(\w+)", source):
        assert statement == "replica", f"the {statement} log must be append-only"
