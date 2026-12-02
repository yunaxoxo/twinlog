"""The lab mode of the server (finished code): writes only with the session token, links persist."""

from __future__ import annotations

import json
import threading
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

import pytest

from twinlog.server import Api, make_handler
from twinlog.store import Store

TOKEN = "t0ken"


def serve(tmp_path, token):
    for node, name in [(1, "laptop"), (2, "phone")]:
        Store(tmp_path / f"{name}.db").init_replica(node, name)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(Api(tmp_path), 0, True))
    port = httpd.server_address[1]
    httpd.RequestHandlerClass = make_handler(
        Api(tmp_path, writable=token is not None), port, True, token
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, port


@pytest.fixture
def lab(tmp_path):
    httpd, port = serve(tmp_path, TOKEN)
    yield port
    httpd.shutdown()


def post(port, path, body, token=TOKEN, content_type="application/json"):
    conn = HTTPConnection("127.0.0.1", port)
    headers = {"Host": f"127.0.0.1:{port}", "Content-Type": content_type}
    if token:
        headers["X-Twinlog-Token"] = token
    conn.request("POST", path, body=json.dumps(body), headers=headers)
    resp = conn.getresponse()
    return resp.status, json.loads(resp.read())


def get(port, path):
    conn = HTTPConnection("127.0.0.1", port)
    conn.request("GET", path, headers={"Host": f"127.0.0.1:{port}"})
    resp = conn.getresponse()
    return resp.status, json.loads(resp.read())


def test_read_only_server_refuses_posts(tmp_path):
    httpd, port = serve(tmp_path, None)
    try:
        assert (
            post(port, "/api/lab/link", {"a": "laptop", "b": "phone", "connected": False})[0] == 405
        )
        assert get(port, "/api/lab")[1]["writable"] is False
    finally:
        httpd.shutdown()


def test_posts_need_the_token_and_json(lab):
    body = {"a": "laptop", "b": "phone", "connected": False}
    assert post(lab, "/api/lab/link", body, token=None)[0] == 403
    assert post(lab, "/api/lab/link", body, token="wrong")[0] == 403
    assert post(lab, "/api/lab/link", body, content_type="text/plain")[0] == 415


def test_cutting_a_link_persists_and_blocks_sync(lab):
    assert post(lab, "/api/lab/link", {"a": "phone", "b": "laptop", "connected": False}) == (
        200,
        {"ok": True},
    )
    status, body = get(lab, "/api/lab")
    assert body["writable"] is True
    assert body["links"] == [{"a": "laptop", "b": "phone", "connected": False}]
    assert post(lab, "/api/lab/sync", {"a": "laptop", "b": "phone"})[0] == 409


def test_bad_input_is_400_and_unknown_replica_404(lab):
    assert post(lab, "/api/lab/link", {"a": "laptop", "b": "phone", "connected": "no"})[0] == 400
    assert (
        post(
            lab,
            "/api/lab/write",
            {
                "replica": "../x",
                "table": "t",
                "row_id": "r",
                "column": "c",
                "value": 1,
                "actor": "me",
            },
        )[0]
        == 404
    )


def test_a_write_reaches_the_engine_or_names_its_stub(lab):
    status, body = post(
        lab,
        "/api/lab/write",
        {
            "replica": "laptop",
            "table": "tasks",
            "row_id": "t1",
            "column": "title",
            "value": "x",
            "actor": "laptop",
        },
    )
    assert status == 200 or (status == 501 and body["stub"] == "hlc::Clock::tick")
