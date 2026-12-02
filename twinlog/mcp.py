"""``twinlog mcp``: a Model Context Protocol server over stdio, for AI agents. Finished plumbing.

An agent reads rows and proposes edits. Every edit it makes is written as
``agent:<name>``, so it lands in the quarantine log and waits for a person
(``twinlog pending`` / ``twinlog approve``, or the lab page). The agent cannot
choose its actor and cannot write to the committed log.

Standard output carries JSON-RPC lines only; messages go to standard error.
"""

from __future__ import annotations

import json
import sys
from typing import IO, Any

from twinlog import __version__
from twinlog.errors import TwinlogError, stub_name
from twinlog.replica import Replica

PROTOCOL = "2025-06-18"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "twinlog_rows",
        "description": "The current rows of one table (or every table), as JSON.",
        "inputSchema": {
            "type": "object",
            "properties": {"table": {"type": "string"}},
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "twinlog_propose_set",
        "description": "Propose writing one cell. The edit waits for a person to approve it.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "table": {"type": "string"},
                "row_id": {"type": "string"},
                "column": {"type": "string"},
                "value": {"type": ["string", "number", "boolean", "null"]},
            },
            "required": ["table", "row_id", "column", "value"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    },
    {
        "name": "twinlog_propose_delete",
        "description": "Propose deleting one row. The deletion waits for a person to approve it.",
        "inputSchema": {
            "type": "object",
            "properties": {"table": {"type": "string"}, "row_id": {"type": "string"}},
            "required": ["table", "row_id"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False},
    },
    {
        "name": "twinlog_my_pending",
        "description": "Edits this agent proposed that no person has reviewed yet.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
]


class ToolError(Exception):
    """Reported to the agent as a tool result with ``isError: true``."""


def _string(args: dict[str, Any], key: str) -> str:
    value = args.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise ToolError(f"{key} must be a non-empty string of at most 200 characters")
    return value


class Server:
    def __init__(self, replica: Replica, agent: str) -> None:
        self.replica = replica
        self.actor = f"agent:{agent}"

    def call(self, name: str, args: dict[str, Any]) -> object:
        match name:
            case "twinlog_rows":
                rows = self.replica.state()
                table = args.get("table")
                return rows if table is None else {table: rows.get(str(table), {})}
            case "twinlog_propose_set":
                value = args.get("value")
                if not (value is None or isinstance(value, str | int | float | bool)):
                    raise ToolError("value must be a JSON scalar")
                op = self.replica.set(
                    _string(args, "table"),
                    _string(args, "row_id"),
                    _string(args, "column"),
                    value,
                    actor=self.actor,
                )
                return {"op_id": op.op_id, "status": "waiting for a person to approve"}
            case "twinlog_propose_delete":
                op = self.replica.delete(
                    _string(args, "table"), _string(args, "row_id"), actor=self.actor
                )
                return {"op_id": op.op_id, "status": "waiting for a person to approve"}
            case "twinlog_my_pending":
                return [c.__dict__ for c in self.replica.pending() if c.actor == self.actor]
        raise ToolError(f"no tool {name!r}")

    def handle(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        """One JSON-RPC message in, at most one out (notifications get no reply)."""
        if "id" not in msg:
            return None
        rid, method = msg["id"], msg.get("method")
        params = msg.get("params") or {}

        def result(value: object) -> dict[str, Any]:
            return {"jsonrpc": "2.0", "id": rid, "result": value}

        if method == "initialize":
            return result(
                {
                    "protocolVersion": params.get("protocolVersion", PROTOCOL),
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "twinlog", "version": __version__},
                }
            )
        if method == "ping":
            return result({})
        if method == "tools/list":
            return result({"tools": TOOLS})
        if method == "tools/call":
            name = params.get("name")
            args = params.get("arguments") or {}
            if not isinstance(name, str) or not isinstance(args, dict):
                return {
                    "jsonrpc": "2.0",
                    "id": rid,
                    "error": {"code": -32602, "message": "bad params"},
                }
            try:
                text, failed = json.dumps(self.call(name, args)), False
            except (ToolError, TwinlogError) as exc:
                text, failed = str(exc), True
            except BaseException as exc:  # an unbuilt stub, or the clock refusing
                stub = stub_name(exc)
                if stub is None and type(exc).__name__ not in {
                    "ClockSkewError",
                    "ClockOverflowError",
                }:
                    raise
                text, failed = (f"twinlog is not built yet: {stub}" if stub else str(exc)), True
            return result({"content": [{"type": "text", "text": text}], "isError": failed})
        return {
            "jsonrpc": "2.0",
            "id": rid,
            "error": {"code": -32601, "message": f"no method {method!r}"},
        }


def run(
    replica: Replica, agent: str, stdin: IO[str] = sys.stdin, stdout: IO[str] = sys.stdout
) -> None:
    server = Server(replica, agent)
    for line in stdin:
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            reply: dict[str, Any] | None = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "parse error"},
            }
        else:
            reply = (
                server.handle(msg)
                if isinstance(msg, dict)
                else {
                    "jsonrpc": "2.0",
                    "id": None,
                    "error": {"code": -32600, "message": "invalid request"},
                }
            )
        if reply is not None:
            stdout.write(json.dumps(reply) + "\n")
            stdout.flush()
