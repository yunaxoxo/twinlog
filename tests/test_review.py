"""Quarantine review (twinlog/review.py). Needs the clock, so it also waits on Phase 1."""

from __future__ import annotations

import pytest

from tests.helpers import call_or_skip, replica
from twinlog import review
from twinlog.errors import TwinlogError, UnknownOpError


@pytest.fixture
def laptop(tmp_path, native):
    return replica(tmp_path, "laptop", 1)


def test_agent_writes_land_in_quarantine_only(laptop) -> None:
    call_or_skip(laptop.set, "tasks", "t1", "title", "x", actor="agent:planner")
    assert laptop.store.committed() == []
    assert len(laptop.store.quarantined()) == 1


def test_approve_appends_a_new_committed_op(laptop) -> None:
    proposed = call_or_skip(laptop.set, "tasks", "t1", "title", "x", actor="agent:planner")
    human = laptop.set("tasks", "t1", "due", "Fri", actor="laptop")
    promoted = call_or_skip(review.approve, laptop, proposed.op_id, "sam")
    assert promoted.op_id != proposed.op_id
    assert promoted.derived_from == proposed.op_id
    assert promoted.actor == "sam"
    assert promoted.hlc > human.hlc > proposed.hlc
    assert laptop.store.quarantined_op(proposed.op_id) == proposed  # untouched
    assert laptop.store.quarantined(pending_only=True) == []


def test_reject_leaves_the_committed_log_alone(laptop) -> None:
    proposed = call_or_skip(laptop.set, "tasks", "t1", "title", "x", actor="agent:planner")
    call_or_skip(review.reject, laptop, proposed.op_id, "sam")
    assert laptop.store.committed() == []
    assert [r.verdict for r in laptop.store.reviews()] == ["reject"]


def test_unknown_and_double_reviews_raise(laptop) -> None:
    with pytest.raises(UnknownOpError):
        call_or_skip(review.approve, laptop, "nope", "sam")
    proposed = call_or_skip(laptop.set, "tasks", "t1", "title", "x", actor="agent:planner")
    call_or_skip(review.reject, laptop, proposed.op_id, "sam")
    with pytest.raises(TwinlogError):
        review.approve(laptop, proposed.op_id, "sam")
    assert laptop.store.committed() == []
