"""Hybrid Logical Clock (twinlog_core/src/hlc.rs)."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tests.helpers import call_or_skip

U32 = st.integers(0, 2**32 - 1)
WALL = st.integers(0, 2**48)
HLCS = st.tuples(WALL, U32, U32)


def test_tick_is_after_last_and_carries_node(native) -> None:
    h = call_or_skip(native.hlc_tick, 5, (1_000, 0, 5), 2_000)
    assert h > (1_000, 0, 5)
    assert h[2] == 5


def test_tick_survives_wall_clock_going_backwards(native) -> None:
    last = (10_000, 3, 5)
    h = call_or_skip(native.hlc_tick, 5, last, 9_000)  # the device clock jumped back 1 s
    assert h > last


def test_tick_follows_physical_time_when_it_is_ahead(native) -> None:
    h = call_or_skip(native.hlc_tick, 5, (1_000, 7, 5), 2_000)
    assert h == (2_000, 0, 5)


@given(node=U32, last=HLCS, now=WALL)
def test_tick_is_strictly_monotonic(native, node, last, now) -> None:
    last = (last[0], min(last[1], 2**32 - 2), node)
    h = call_or_skip(native.hlc_tick, node, last, now)
    assert h > last and h[2] == node


def test_receive_is_after_both(native) -> None:
    local, remote = (5_000, 2, 1), (5_000, 9, 2)
    h = call_or_skip(native.hlc_receive, 1, local, remote, 4_000)
    assert h > local and h > remote and h[2] == 1


def test_receive_rejects_excessive_skew(native) -> None:
    far = (10_000 + native.MAX_OFFSET_MS + 1, 0, 2)
    with pytest.raises(native.ClockSkewError):
        call_or_skip(native.hlc_receive, 1, (0, 0, 1), far, 10_000)


def test_receive_accepts_skew_at_the_bound(native) -> None:
    edge = (10_000 + native.MAX_OFFSET_MS, 0, 2)
    assert call_or_skip(native.hlc_receive, 1, (0, 0, 1), edge, 10_000) > edge


def test_logical_overflow_is_an_error(native) -> None:
    with pytest.raises(native.ClockOverflowError):
        call_or_skip(native.hlc_tick, 1, (5_000, 2**32 - 1, 1), 5_000)


@given(a=HLCS, b=HLCS)
def test_bytes_sort_like_timestamps(native, a, b) -> None:
    ea, eb = call_or_skip(native.hlc_to_bytes, a), call_or_skip(native.hlc_to_bytes, b)
    assert len(ea) == 16
    assert (ea < eb) == (a < b)
    assert call_or_skip(native.hlc_from_bytes, ea) == a
