"""The ``twinlog`` command. Finished plumbing over the modules that hold the logic.

Standard output carries data only (JSON, JSON lines); messages go to standard
error. Exit codes: 0 success, 1 a twinlog error (including an unbuilt stub, a
skewed clock or an unknown op), 2 a usage error (argparse's own).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from twinlog import lab, mcp, review, server, sync
from twinlog.errors import StubNotImplementedError, TwinlogError, stub_name
from twinlog.model import Scalar
from twinlog.replica import Replica
from twinlog.store import Store

DEFAULT_REPLICA = Path(".twinlog/replica.db")


def _value(text: str) -> Scalar:
    """A JSON scalar if it parses as one, otherwise the text itself."""
    try:
        value = json.loads(text)
    except json.JSONDecodeError:
        return text
    return value if isinstance(value, str | int | float | bool) or value is None else text


def _open(path: Path) -> Replica:
    if not path.exists():
        raise TwinlogError(f"no replica at {path}; run `twinlog init {path}`")
    return Replica(Store(path))


def _print_json(data: object) -> None:
    json.dump(data, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="twinlog", description="Local-first sync engine.")
    sub = p.add_subparsers(dest="command", required=True)

    def replica_arg(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("-r", "--replica", type=Path, default=DEFAULT_REPLICA)

    sp = sub.add_parser("init", help="create a replica")
    replica_arg(sp)
    sp.add_argument("--name", required=True)
    sp.add_argument("--node", type=int, required=True, help="unique node id (0 to 2^32-1)")

    sp = sub.add_parser("set", help="write one cell")
    replica_arg(sp)
    sp.add_argument("table")
    sp.add_argument("row_id")
    sp.add_argument("column")
    sp.add_argument("value", help="a JSON scalar, or plain text")
    sp.add_argument("--actor", help="default: the replica's name; agent:<name> quarantines")

    sp = sub.add_parser("delete", help="delete one row")
    replica_arg(sp)
    sp.add_argument("table")
    sp.add_argument("row_id")
    sp.add_argument("--actor")

    sp = sub.add_parser("log", help="print a log as JSON lines")
    replica_arg(sp)
    sp.add_argument("--quarantine", action="store_true", help="the quarantine log instead")

    sp = sub.add_parser("state", help="print materialized rows")
    replica_arg(sp)
    sp.add_argument("--at", help="time travel: <wall_ms>.<logical>@<node hex>")

    sp = sub.add_parser("pending", help="print what pending agent ops would change")
    replica_arg(sp)

    for verb in ("approve", "reject"):
        sp = sub.add_parser(verb, help=f"{verb} a quarantined op")
        replica_arg(sp)
        sp.add_argument("op_id")
        sp.add_argument("--reviewer", required=True)

    sp = sub.add_parser("sync", help="reconcile two replicas")
    sp.add_argument("a", type=Path)
    sp.add_argument("b", type=Path)

    sp = sub.add_parser("lab", help="create the split-brain lab and play its scenario")
    sp.add_argument("directory", type=Path, nargs="?", default=Path(".twinlog/lab"))

    sp = sub.add_parser(
        "mcp", help="serve one replica to an AI agent over MCP (stdio); its edits are quarantined"
    )
    replica_arg(sp)
    sp.add_argument(
        "--agent", default="mcp", help="the agent's name; its edits are written as agent:<name>"
    )

    sp = sub.add_parser("ui", help="serve the lab page for a directory of replicas")
    sp.add_argument("directory", type=Path, nargs="?", default=Path(".twinlog/lab"))
    sp.add_argument("--host", default="127.0.0.1")
    sp.add_argument("--port", type=int, default=8766)
    sp.add_argument(
        "--lab",
        action="store_true",
        help="let the page write, sync, cut links and review (loopback only, token-guarded)",
    )
    return p


def run(args: argparse.Namespace) -> None:
    match args.command:
        case "init":
            Store(args.replica).init_replica(args.node, args.name)
            print(
                f"twinlog: replica {args.name!r} (node {args.node}) at {args.replica}",
                file=sys.stderr,
            )
        case "set":
            r = _open(args.replica)
            op = r.set(
                args.table, args.row_id, args.column, _value(args.value), actor=args.actor or r.name
            )
            print(op.line())
        case "delete":
            r = _open(args.replica)
            print(r.delete(args.table, args.row_id, actor=args.actor or r.name).line())
        case "log":
            r = _open(args.replica)
            ops = r.store.quarantined() if args.quarantine else r.store.committed()
            for op in sorted(ops, key=lambda o: (o.hlc, o.op_id)):
                print(op.line())
        case "state":
            r = _open(args.replica)
            _print_json(r.state(server.parse_hlc(args.at) if args.at else None))
        case "pending":
            _print_json([c.__dict__ for c in _open(args.replica).pending()])
        case "approve":
            print(review.approve(_open(args.replica), args.op_id, args.reviewer).line())
        case "reject":
            rv = review.reject(_open(args.replica), args.op_id, args.reviewer)
            print(json.dumps({"op_id": rv.op_id, "verdict": rv.verdict}))
        case "sync":
            report = sync.reconcile(_open(args.a), _open(args.b))
            _print_json(report.__dict__)
        case "lab":
            if any(args.directory.glob("*.db")):
                raise TwinlogError(
                    f"{args.directory} already holds replicas; pick an empty directory"
                )
            lab.seed(args.directory)
            print(
                f"twinlog: lab seeded in {args.directory}; `twinlog ui {args.directory}`",
                file=sys.stderr,
            )
        case "mcp":
            if not args.agent.replace("-", "").replace("_", "").isalnum():
                raise TwinlogError("--agent may contain only letters, digits, - and _")
            mcp.run(_open(args.replica), args.agent)
        case "ui":
            server.serve(args.directory, args.host, args.port, lab_mode=args.lab)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        run(args)
    except TwinlogError as exc:
        print(f"twinlog: {exc}", file=sys.stderr)
        return 1
    except BaseException as exc:  # Rust todo!() and the skew error arrive here
        stub = stub_name(exc)
        if stub is not None:
            print(f"twinlog: {StubNotImplementedError(stub)}", file=sys.stderr)
            return 1
        if type(exc).__name__ in {"ClockSkewError", "ClockOverflowError"}:
            print(f"twinlog: {exc}", file=sys.stderr)
            return 1
        raise
    return 0
