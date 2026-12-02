"""Anti-entropy sync (twinlog/sync.py), and the convergence property it exists for."""

from __future__ import annotations

from tests.helpers import FakeClock, call_or_skip, replica
from twinlog import sync


def pair(tmp_path, native):
    return replica(tmp_path, "a", 1, FakeClock(1_000)), replica(tmp_path, "b", 2, FakeClock(1_400))


def test_partitioned_edits_converge(tmp_path, native) -> None:
    a, b = pair(tmp_path, native)
    call_or_skip(a.set, "tasks", "t1", "title", "from a", actor="a")
    b.set("tasks", "t1", "title", "from b", actor="b")
    b.set("tasks", "t1", "due", "Fri", actor="b")
    report = call_or_skip(sync.reconcile, a, b)
    assert report.converged
    assert a.store.committed_ids() == b.store.committed_ids()
    assert call_or_skip(a.state) == b.state()


def test_reconciling_equal_replicas_sends_nothing(tmp_path, native) -> None:
    a, b = pair(tmp_path, native)
    call_or_skip(a.set, "tasks", "t1", "title", "x", actor="a")
    call_or_skip(sync.reconcile, a, b)
    again = sync.reconcile(a, b)
    assert (again.sent_to_a, again.sent_to_b, again.differing_buckets) == (0, 0, [])


def test_quarantined_ops_never_sync(tmp_path, native) -> None:
    a, b = pair(tmp_path, native)
    call_or_skip(a.set, "tasks", "t1", "title", "proposal", actor="agent:x")
    call_or_skip(sync.reconcile, a, b)
    assert b.store.committed() == [] and b.store.quarantined() == []


def test_apply_remote_is_idempotent_and_advances_the_clock(tmp_path, native) -> None:
    a, b = pair(tmp_path, native)
    sent = call_or_skip(a.set, "tasks", "t1", "title", "x", actor="a")
    assert call_or_skip(sync.apply_remote, b, [sent, sent]) == 1
    assert sync.apply_remote(b, [sent]) == 0
    assert b.store.last_hlc() > sent.hlc
