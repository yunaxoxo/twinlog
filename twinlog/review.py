"""Approving and rejecting quarantined ops. **Both function bodies are yours to write.**

The rule that makes the quarantine lane safe and keeps the log append-only:
approval never edits the quarantined op. It appends a *new* committed op,
stamped now, with ``derived_from`` naming the quarantined op, plus a
:class:`~twinlog.model.Review` row. A rejection appends only the review.

Acceptance tests: ``tests/test_review.py``.
"""

from __future__ import annotations

from twinlog.model import Op, Review
from twinlog.replica import Replica


def approve(replica: Replica, op_id: str, reviewer: str) -> Op:
    """Promote the pending quarantined op ``op_id`` into the committed log.

    Contract:

    * Raises :class:`~twinlog.errors.UnknownOpError` if ``op_id`` is not in the
      quarantine log, and :class:`~twinlog.errors.TwinlogError` if it was already
      reviewed. Neither log changes when it raises.
    * Appends exactly one committed op: same table, row, kind, column and
      value as the quarantined op; a fresh timestamp from ``replica.stamp()``;
      a fresh op id; ``actor`` is the *reviewer*; ``derived_from`` is ``op_id``.
    * Appends one ``Review(verdict="approve", committed_op_id=<new op id>)``.
    * Both appends happen in one transaction (``replica.store.transaction()``).
    * Returns the new committed op.

    Hints: why must the new op get a fresh timestamp rather than reuse the
    agent's? Consider a human who edited the same cell *after* the agent
    proposed its change but *before* approval: who should win, and what would
    time travel show at a moment between the proposal and the approval?
    """
    raise NotImplementedError("twinlog/review.py: approve")


def reject(replica: Replica, op_id: str, reviewer: str) -> Review:
    """Record a rejection: append only a ``Review(verdict="reject")``.

    The committed log is untouched.

    Same error contract as :func:`approve`.
    """
    raise NotImplementedError("twinlog/review.py: reject")
