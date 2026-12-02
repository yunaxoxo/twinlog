"""The command line (finished code)."""

from __future__ import annotations

import json

from tests.helpers import op
from twinlog.cli import main
from twinlog.store import Store


def test_init_and_log_jsonl(tmp_path, capsys) -> None:
    path = tmp_path / "r.db"
    assert main(["init", "-r", str(path), "--name", "laptop", "--node", "1"]) == 0
    s = Store(path)
    with s.transaction():
        s.append_committed(op("a-1", 20))
        s.append_committed(op("a-0", 10))
    capsys.readouterr()
    assert main(["log", "-r", str(path)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [json.loads(line)["op_id"] for line in lines] == ["a-0", "a-1"]


def test_missing_replica_is_exit_1(tmp_path, capsys) -> None:
    assert main(["log", "-r", str(tmp_path / "none.db")]) == 1
    assert "twinlog init" in capsys.readouterr().err


def test_an_unbuilt_stub_is_reported_not_raised(tmp_path, capsys) -> None:
    path = tmp_path / "r.db"
    main(["init", "-r", str(path), "--name", "laptop", "--node", "1"])
    code = main(["state", "-r", str(path)])
    err = capsys.readouterr().err
    assert code == 0 or "not built yet" in err
