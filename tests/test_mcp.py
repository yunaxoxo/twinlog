"""`twinlog mcp` (finished plumbing): the protocol, and that an agent can only propose."""

from __future__ import annotations

import json
import subprocess
import sys

from twinlog.store import Store


class Raw:
    """A line sent exactly as written (to send something that is not JSON)."""

    def __init__(self, text: str) -> None:
        self.text = text


def session(tmp_path, *messages, agent="planner"):
    path = tmp_path / "laptop.db"
    Store(path).init_replica(1, "laptop")
    stdin = "".join((m.text if isinstance(m, Raw) else json.dumps(m)) + "\n" for m in messages)
    out = subprocess.run(
        [sys.executable, "-m", "twinlog", "mcp", "-r", str(path), "--agent", agent],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=30,
    )
    return out, [json.loads(line) for line in out.stdout.splitlines()]


INIT = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {"protocolVersion": "2025-06-18"},
}


def call(rid, name, **arguments):
    return {
        "jsonrpc": "2.0",
        "id": rid,
        "method": "tools/call",
        "params": {"name": name, "arguments": arguments},
    }


def test_handshake_and_tool_list(tmp_path):
    _, replies = session(
        tmp_path,
        INIT,
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
    )
    assert replies[0]["result"]["serverInfo"]["name"] == "twinlog"
    tools = {t["name"]: t for t in replies[1]["result"]["tools"]}
    assert set(tools) == {
        "twinlog_rows",
        "twinlog_propose_set",
        "twinlog_propose_delete",
        "twinlog_my_pending",
    }
    assert tools["twinlog_rows"]["annotations"]["readOnlyHint"] is True
    assert "actor" not in json.dumps(tools["twinlog_propose_set"]["inputSchema"]), (
        "an agent never picks its actor"
    )


def test_a_proposal_is_quarantined_or_names_the_missing_stub(tmp_path):
    out, replies = session(
        tmp_path,
        INIT,
        call(2, "twinlog_propose_set", table="tasks", row_id="t1", column="title", value="x"),
    )
    result = replies[1]["result"]
    if result["isError"]:
        assert "not built yet" in result["content"][0]["text"]
    else:
        store = Store(tmp_path / "laptop.db")
        assert store.committed() == []
        assert [o.actor for o in store.quarantined()] == ["agent:planner"]


def test_bad_arguments_are_tool_errors_not_crashes(tmp_path):
    out, replies = session(
        tmp_path,
        INIT,
        call(2, "twinlog_propose_set", table="", row_id="t1", column="c", value=1),
        call(3, "no_such_tool"),
        Raw("not json"),
        [1, 2],
    )
    assert out.returncode == 0
    assert replies[1]["result"]["isError"] and replies[2]["result"]["isError"]
    assert replies[3]["error"]["code"] == -32700  # not JSON at all
    assert replies[4]["error"]["code"] == -32600  # JSON, but not a request object


def test_agent_names_are_restricted(tmp_path):
    out, _ = session(tmp_path, INIT, agent="evil:human")
    assert out.returncode == 1 and "--agent" in out.stderr
