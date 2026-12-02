"""Materializing the committed log into rows. **Every function body here is yours to write.**

The log is the only source of truth; rows are a pure function of it. Nothing
here does I/O, reads a clock, or mutates its arguments.

Acceptance tests: ``tests/test_fold.py`` (they skip themselves while a body
still raises ``NotImplementedError``).
"""

from __future__ import annotations

from collections.abc import Iterable

from twinlog.model import CellChange, Hlc, Op, Rows


def fold(ops: Iterable[Op]) -> Rows:
    """Materialize a set of committed ops into rows.

    Contract:

    * **Last writer wins, per cell.** For each ``(table, row_id, column)`` the
      value is that of the ``set`` op with the greatest :class:`~twinlog.model.Hlc`.
      Two writes to different columns of one row never affect each other.
    * **Delete wins.** A row with at least one ``delete`` op is absent from the
      result, whatever the timestamps of its writes, before or after.
    * **Order-free.** The result depends only on the *set* of ops: any
      permutation, and any number of duplicates, give an equal result.
    * A table with no surviving rows is absent from the result.

    Hints: the "order-free" property is the whole game. Ask whether your loop
    ever lets an earlier-processed op beat a later one for any reason other
    than its timestamp. And why must "delete wins" not depend on the delete's
    timestamp for the order-free property to hold?
    """
    raise NotImplementedError("twinlog/fold.py: fold")


def state_at(ops: Iterable[Op], at: Hlc) -> Rows:
    """The rows as they were at time ``at``: :func:`fold` of the ops with ``hlc <= at``.

    This is time travel. It is exact because the log is append-only and every
    op carries the timestamp it was created with.
    """
    raise NotImplementedError("twinlog/fold.py: state_at")


def shadow(committed: Iterable[Op], pending: Iterable[Op]) -> list[CellChange]:
    """What each pending (quarantined, unreviewed) op would change, against current committed state.

    Contract:

    * One :class:`~twinlog.model.CellChange` per pending op, ordered by the
      pending op's timestamp, then ``op_id``.
    * ``before`` is the cell's value in ``fold(committed)`` (``None`` if absent);
      ``after`` is the pending op's value. For a pending ``delete``, ``column``,
      ``before`` and ``after`` are ``None`` and ``deletes_row`` is ``True``.
    * Each change is judged against committed state alone, never against other
      pending ops: an agent's edits are reviewed one by one.
    * Pure: computing the shadow never changes either log.
    """
    raise NotImplementedError("twinlog/fold.py: shadow")
