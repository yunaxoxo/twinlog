"""Merkle anti-entropy tree (twinlog_core/src/merkle.rs)."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import call_or_skip

IDS = st.lists(st.text(min_size=1, max_size=12), max_size=20)


def leaves(native, filled: dict[int, list[str]] | None = None) -> list[bytes]:
    filled = filled or {}
    return [call_or_skip(native.leaf_digest, filled.get(i, [])) for i in range(native.LEAVES)]


def test_empty_leaf_is_zero(native) -> None:
    assert call_or_skip(native.leaf_digest, []) == bytes(32)


@given(ids=IDS, data=st.data())
def test_leaf_ignores_order_and_duplicates(native, ids, data) -> None:
    shuffled = data.draw(st.permutations(ids))
    assert call_or_skip(native.leaf_digest, ids) == call_or_skip(native.leaf_digest, shuffled + ids)


def test_leaf_framing_prevents_concatenation_collisions(native) -> None:
    assert call_or_skip(native.leaf_digest, ["ab", "c"]) != call_or_skip(
        native.leaf_digest, ["a", "bc"]
    )


def test_bucket_is_in_range_and_deterministic(native) -> None:
    for wall in (0, 59_999, 60_000, 10**12):
        b = call_or_skip(native.bucket_of, (wall, 0, 1))
        assert 0 <= b < native.LEAVES
        assert b == call_or_skip(native.bucket_of, (wall, 99, 7))


def test_tree_shape_and_root(native) -> None:
    levels = call_or_skip(native.merkle_build, leaves(native))
    assert [len(level) for level in levels] == [native.LEAVES >> i for i in range(len(levels))]
    assert len(levels[-1]) == 1


def test_diff_finds_exactly_the_changed_leaves(native) -> None:
    a = call_or_skip(native.merkle_build, leaves(native))
    b = call_or_skip(native.merkle_build, leaves(native, {3: ["x"], 200: ["y", "z"]}))
    assert call_or_skip(native.merkle_diff, a, a) == []
    assert call_or_skip(native.merkle_diff, a, b) == [3, 200]
    assert a[-1] != b[-1]
