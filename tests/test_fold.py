"""Materializing the log (twinlog/fold.py). Pure functions: no clock or extension needed."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import call_or_skip, op
from twinlog import fold
from twinlog.model import Hlc


def test_last_writer_wins_per_cell() -> None:
    ops = [op("a-0", 10, value="old"), op("b-0", 20, node=2, value="new")]
    assert call_or_skip(fold.fold, ops) == {"tasks": {"t1": {"title": "new"}}}


def test_columns_merge_independently() -> None:
    ops = [op("a-0", 10, column="title", value="T"), op("b-0", 5, node=2, column="due", value="D")]
    assert call_or_skip(fold.fold, ops) == {"tasks": {"t1": {"title": "T", "due": "D"}}}


def test_node_breaks_wall_and_logical_ties() -> None:
    ops = [op("a-0", 10, node=1, value="one"), op("b-0", 10, node=2, value="two")]
    assert call_or_skip(fold.fold, ops)["tasks"]["t1"]["title"] == "two"


def test_delete_wins_even_against_a_later_write() -> None:
    ops = [op("a-0", 10), op("a-1", 20, kind="delete"), op("b-0", 30, node=2, value="late")]
    assert call_or_skip(fold.fold, ops) == {}


def test_empty_log() -> None:
    assert call_or_skip(fold.fold, []) == {}


OPS = st.lists(
    st.builds(
        op,
        op_id=st.uuids().map(str),
        wall_ms=st.integers(0, 50),
        logical=st.integers(0, 3),
        node=st.integers(1, 3),
        row_id=st.sampled_from(["t1", "t2"]),
        column=st.sampled_from(["title", "due"]),
        value=st.one_of(st.none(), st.integers(), st.text(max_size=3)),
        kind=st.sampled_from(["set", "set", "set", "delete"]),
    ),
    max_size=25,
)


@given(ops=OPS, data=st.data())
def test_fold_depends_only_on_the_set_of_ops(ops, data) -> None:
    shuffled = data.draw(st.permutations(ops))
    duplicated = shuffled + data.draw(st.lists(st.sampled_from(ops))) if ops else shuffled
    assert call_or_skip(fold.fold, ops) == call_or_skip(fold.fold, duplicated)


def test_state_at_is_the_fold_of_the_prefix() -> None:
    ops = [op("a-0", 10, value="v1"), op("a-1", 20, value="v2"), op("a-2", 30, kind="delete")]
    assert call_or_skip(fold.state_at, ops, Hlc(15, 0, 1)) == {"tasks": {"t1": {"title": "v1"}}}
    assert call_or_skip(fold.state_at, ops, Hlc(20, 0, 1)) == {"tasks": {"t1": {"title": "v2"}}}
    assert call_or_skip(fold.state_at, ops, Hlc(9, 0, 1)) == {}
    assert call_or_skip(fold.state_at, ops, Hlc(30, 0, 1)) == {}


def test_shadow_compares_each_pending_op_with_committed_state() -> None:
    committed = [op("a-0", 10, value="Draft")]
    pending = [
        op("q-1", 40, actor="agent:x", column="due", value="Fri"),
        op("q-0", 30, actor="agent:x", value="Draft v2"),
        op("q-2", 50, actor="agent:x", kind="delete"),
    ]
    changes = call_or_skip(fold.shadow, committed, pending)
    assert [c.op_id for c in changes] == ["q-0", "q-1", "q-2"]
    assert (changes[0].before, changes[0].after) == ("Draft", "Draft v2")
    assert (changes[1].before, changes[1].after) == (None, "Fri")
    assert changes[2].deletes_row and changes[2].column is None
