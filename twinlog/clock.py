"""Glue between a replica's persisted clock and the Rust HLC. Finished.

The Rust side is stateless across calls: each call restores the clock from the
last timestamp stored in SQLite, advances it, and the caller persists the
result in the same transaction as the op it stamps. A crash therefore never
leaves an op whose timestamp the clock has forgotten.
"""

from __future__ import annotations

import time
from types import ModuleType

from twinlog.errors import NativeExtensionMissingError
from twinlog.model import Hlc


def native() -> ModuleType:
    try:
        from twinlog import _core
    except ImportError as exc:  # the extension was never built
        raise NativeExtensionMissingError() from exc
    return _core


def now_ms() -> int:
    return time.time_ns() // 1_000_000


def tick(node: int, last: Hlc, now: int | None = None) -> Hlc:
    """Timestamp for a local event."""
    return Hlc(*native().hlc_tick(node, tuple(last), now_ms() if now is None else now))


def receive(node: int, last: Hlc, remote: Hlc, now: int | None = None) -> Hlc:
    """Timestamp for receiving ``remote``. Raises ``_core.ClockSkewError`` on excessive skew."""
    return Hlc(
        *native().hlc_receive(node, tuple(last), tuple(remote), now_ms() if now is None else now)
    )
