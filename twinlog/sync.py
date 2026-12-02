"""Anti-entropy sync between replicas. **The three function bodies are yours to write.**

Two replicas converge by comparing Merkle trees over their *committed* logs
(see ``twinlog_core/src/merkle.rs``), then exchanging only the ops in buckets
whose leaves differ. Quarantined ops and reviews are never part of a tree and
never leave the replica that holds them.

This module syncs two replicas in one process. A network transport is a
later phase; it carries the same three steps over a wire.

Acceptance tests: ``tests/test_sync.py``.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from twinlog.model import Op
from twinlog.replica import Replica

Tree = list[list[bytes]]
"""Merkle levels, leaves first (``twinlog._core.merkle_build``)."""


@dataclass(frozen=True)
class SyncReport:
    """What one reconciliation did, for the CLI and the lab."""

    differing_buckets: list[int]
    sent_to_a: int
    """Ops ``a`` received (and did not already have)."""
    sent_to_b: int
    converged: bool
    """True when both trees have equal roots afterwards."""


def tree(replica: Replica) -> Tree:
    """The Merkle tree of a replica's committed log.

    Each committed op's id goes into leaf ``bucket_of(op.hlc)``; each leaf is
    ``leaf_digest`` of its ids; ``merkle_build`` makes the levels. Only the
    committed log is read.
    """
    raise NotImplementedError("twinlog/sync.py: tree")


def apply_remote(replica: Replica, ops: Iterable[Op]) -> int:
    """Append ops received from a peer. Returns how many were new.

    Contract:

    * Idempotent: an op whose id is already present is skipped, not an error.
    * For each new op the clock observes its timestamp (``replica.observe``),
      so the next local write is stamped after everything this replica has seen.
    * An op whose timestamp is rejected for clock skew is not appended, and the
      error propagates. Ops appended before it stay appended.
    * Never appends to the quarantine log. An op whose actor starts with
      ``agent:`` is refused with :class:`~twinlog.errors.TwinlogError` before
      anything is appended for it: only approved entries travel.

    Hint: what is the smallest unit that must be one transaction, the whole
    batch or one op? What does each choice mean for a batch that fails halfway?
    """
    raise NotImplementedError("twinlog/sync.py: apply_remote")


def reconcile(a: Replica, b: Replica) -> SyncReport:
    """Make two replicas' committed logs equal.

    Contract: afterwards ``set(a.store.committed_ids()) == set(b.store.committed_ids())``
    and both trees have equal roots. Only ops in differing buckets are sent.
    Reconciling two already-equal replicas sends nothing and writes nothing.
    """
    raise NotImplementedError("twinlog/sync.py: reconcile")
