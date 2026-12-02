"""The lab API (finished code)."""

from __future__ import annotations

import json
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import pytest

from tests.helpers import op
from twinlog.server import Api, make_handler
from twinlog.store import Store


@pytest.fixture
def server(tmp_path):
    s = Store(tmp_path / "laptop.db")
    s.init_replica(1, "laptop")
    with s.transaction():
        s.append_committed(op("a-0", 10))
    s.close()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Api(tmp_path), 0, True))
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(Api(tmp_path), port, True)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield port
    httpd.shutdown()


def get(port: int, path: str, host: str | None = None) -> tuple[int, dict]:
    conn = HTTPConnection("127.0.0.1", port)
    conn.request("GET", path, headers={"Host": host or f"127.0.0.1:{port}"})
    resp = conn.getresponse()
    return resp.status, json.loads(resp.read())


def test_status_and_lab(server) -> None:
    assert get(server, "/api/status") == (
        200,
        {"source": "live", "version": "0.1.0", "replicas": ["laptop"]},
    )
    status, body = get(server, "/api/lab")
    assert status == 200
    assert body["replicas"][0]["committed"][0]["op_id"] == "a-0"


def test_foreign_host_is_refused(server) -> None:
    assert get(server, "/api/status", host="evil.example")[0] == 403


def test_unknown_replica_is_404(server) -> None:
    assert get(server, "/api/state?replica=nope")[0] == 404


def test_state_is_rows_or_names_its_stub(server) -> None:
    status, body = get(server, "/api/state?replica=laptop")
    if status == 501:
        assert body["stub"] == "twinlog/fold.py: fold"
    else:
        assert body == {"rows": {"tasks": {"t1": {"title": "x"}}}}
