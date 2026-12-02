"""The lab's local JSON API and static page. Standard library only. Finished.

Two modes.

* ``twinlog ui`` is read-only: GET only, every replica opened in SQLite's read-only
  mode. Writes, reviews and syncs happen in the CLI.
* ``twinlog ui --lab`` also accepts a few POSTs, so the page can write a cell, cut
  or reconnect a link, sync a pair and review agent edits. It binds to loopback
  only, prints a URL carrying a random per-session token, and refuses any POST
  without that token in the ``X-Twinlog-Token`` header (a cross-site page cannot
  set that header without a preflight the server never grants).

In both modes a request whose ``Host`` is not a loopback name gets 403 (DNS
rebinding), nothing is logged, and an endpoint that needs an unbuilt stub
answers 501 with ``{"error", "stub"}``.
"""

from __future__ import annotations

import contextlib
import hmac
import json
import mimetypes
import secrets
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from twinlog import __version__, lab, review, sync
from twinlog.errors import TwinlogError, stub_name
from twinlog.lab import open_lab
from twinlog.model import Hlc, Op, Scalar
from twinlog.replica import Replica
from twinlog.store import Store

STATIC = Path(__file__).parent / "ui" / "static"
LOOPBACK = {"127.0.0.1", "localhost", "[::1]"}
MAX_BODY = 64 * 1024
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; font-src 'self'; "
    "img-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'"
)


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, message: str, stub: str | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.stub = stub


def parse_hlc(text: str) -> Hlc:
    """``"<wall_ms>.<logical>@<node hex>"``, the form ``str(Hlc)`` prints."""
    try:
        rest, node = text.split("@")
        wall_ms, logical = rest.split(".")
        return Hlc(int(wall_ms), int(logical), int(node, 16))
    except ValueError as exc:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"bad timestamp {text!r}") from exc


def _sorted(ops: list[Op]) -> list[dict[str, object]]:
    """Display order only; the fold never relies on it."""
    return [op.to_json() for op in sorted(ops, key=lambda o: (o.hlc, o.op_id))]


def _text(body: dict[str, Any], key: str) -> str:
    value = body.get(key)
    if not isinstance(value, str) or not value.strip() or len(value) > 200:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"{key} must be a non-empty string")
    return value.strip()


class Api:
    def __init__(self, directory: Path, writable: bool = False) -> None:
        self.directory = directory
        self.writable = writable

    def _replica(self, name: str) -> Replica:
        replicas = open_lab(self.directory, read_only=True)
        if name not in replicas:
            raise ApiError(HTTPStatus.NOT_FOUND, f"no replica {name!r}")
        return replicas[name]

    def _writable_replica(self, name: str) -> Replica:
        path = self.directory / f"{name}.db"
        if "/" in name or not path.is_file():
            raise ApiError(HTTPStatus.NOT_FOUND, f"no replica {name!r}")
        return Replica(Store(path))

    # Reads ---------------------------------------------------------------------

    def status(self, _q: dict[str, str]) -> object:
        names = sorted(open_lab(self.directory, read_only=True))
        return {"source": "live", "version": __version__, "replicas": names}

    def lab(self, _q: dict[str, str]) -> object:
        out = []
        for name, replica in open_lab(self.directory, read_only=True).items():
            out.append(
                {
                    "name": name,
                    "node": replica.node,
                    "committed": _sorted(replica.store.committed()),
                    "quarantined": _sorted(replica.store.quarantined()),
                    "reviews": [{**r.__dict__, "at": list(r.at)} for r in replica.store.reviews()],
                }
            )
        links = [
            {"a": k.split("|")[0], "b": k.split("|")[1], "connected": v}
            for k, v in lab.read_links(self.directory).items()
        ]
        return {"source": "live", "writable": self.writable, "replicas": out, "links": links}

    def state(self, q: dict[str, str]) -> object:
        replica = self._replica(q.get("replica", ""))
        at = parse_hlc(q["at"]) if q.get("at") else None
        return {"rows": replica.state(at)}

    def shadow(self, q: dict[str, str]) -> object:
        replica = self._replica(q.get("replica", ""))
        return {"changes": [c.__dict__ for c in replica.pending()]}

    def roots(self, _q: dict[str, str]) -> object:
        roots = {}
        for name, replica in open_lab(self.directory, read_only=True).items():
            levels = sync.tree(replica)
            roots[name] = levels[-1][0].hex()
        return {"roots": roots}

    # Lab writes ----------------------------------------------------------------

    def write(self, body: dict[str, Any]) -> object:
        replica = self._writable_replica(_text(body, "replica"))
        value: Scalar = body.get("value")
        if not (value is None or isinstance(value, str | int | float | bool)):
            raise ApiError(HTTPStatus.BAD_REQUEST, "value must be a JSON scalar")
        actor = _text(body, "actor")
        if body.get("delete"):
            op = replica.delete(_text(body, "table"), _text(body, "row_id"), actor=actor)
        else:
            op = replica.set(
                _text(body, "table"),
                _text(body, "row_id"),
                _text(body, "column"),
                value,
                actor=actor,
            )
        return {"op": op.to_json()}

    def link(self, body: dict[str, Any]) -> object:
        connected = body.get("connected")
        if not isinstance(connected, bool):
            raise ApiError(HTTPStatus.BAD_REQUEST, "connected must be true or false")
        try:
            lab.set_link(self.directory, _text(body, "a"), _text(body, "b"), connected)
        except KeyError as exc:
            raise ApiError(HTTPStatus.NOT_FOUND, "no such pair of replicas") from exc
        return {"ok": True}

    def sync_pair(self, body: dict[str, Any]) -> object:
        a, b = _text(body, "a"), _text(body, "b")
        if not lab.is_connected(self.directory, a, b):
            raise ApiError(HTTPStatus.CONFLICT, f"the link between {a} and {b} is cut")
        report = sync.reconcile(self._writable_replica(a), self._writable_replica(b))
        return {"report": report.__dict__}

    def review(self, body: dict[str, Any]) -> object:
        replica = self._writable_replica(_text(body, "replica"))
        op_id, reviewer, verdict = (
            _text(body, "op_id"),
            _text(body, "reviewer"),
            body.get("verdict"),
        )
        if verdict == "approve":
            return {"op": review.approve(replica, op_id, reviewer).to_json()}
        if verdict == "reject":
            review.reject(replica, op_id, reviewer)
            return {"ok": True}
        raise ApiError(HTTPStatus.BAD_REQUEST, "verdict must be approve or reject")


ROUTES = {
    "/api/status": Api.status,
    "/api/lab": Api.lab,
    "/api/state": Api.state,
    "/api/shadow": Api.shadow,
    "/api/roots": Api.roots,
}

POSTS = {
    "/api/lab/write": Api.write,
    "/api/lab/link": Api.link,
    "/api/lab/sync": Api.sync_pair,
    "/api/lab/review": Api.review,
}


def make_handler(
    api: Api, port: int, loopback_only: bool, token: str | None = None
) -> type[BaseHTTPRequestHandler]:
    allowed_hosts = {f"{h}:{port}" for h in LOOPBACK} | LOOPBACK

    class Handler(BaseHTTPRequestHandler):
        server_version = f"twinlog/{__version__}"

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002  never log requests
            pass

        def _send(self, status: int, body: bytes, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: int, data: object) -> None:
            self._send(status, json.dumps(data).encode(), "application/json")

        def _host_ok(self) -> bool:
            if loopback_only and self.headers.get("Host", "") not in allowed_hosts:
                self._json(403, {"error": "forbidden host"})
                return False
            return True

        def _run(self, call: Any) -> None:
            try:
                self._json(200, call())
            except ApiError as exc:
                self._json(exc.status, {"error": str(exc), "stub": exc.stub})
            except TwinlogError as exc:
                self._json(422, {"error": str(exc)})
            except (
                BaseException
            ) as exc:  # a Rust todo!() and the clock errors arrive as BaseException
                stub = stub_name(exc)
                if stub is not None:
                    self._json(501, {"error": f"not built yet: {stub}", "stub": stub})
                elif type(exc).__name__ in {"ClockSkewError", "ClockOverflowError"}:
                    self._json(422, {"error": str(exc)})
                else:
                    raise

        def do_GET(self) -> None:  # noqa: N802
            if not self._host_ok():
                return
            url = urlsplit(self.path)
            route = ROUTES.get(url.path)
            if route is not None:
                query = {k: v[0] for k, v in parse_qs(url.query).items()}
                self._run(lambda: route(api, query))
                return
            self._static(url.path)

        def do_POST(self) -> None:  # noqa: N802
            if not self._host_ok():
                return
            route = POSTS.get(urlsplit(self.path).path)
            if token is None or route is None:
                self._json(405, {"error": "this server is read-only; start it with --lab"})
                return
            sent = self.headers.get("X-Twinlog-Token", "")
            if not hmac.compare_digest(sent.encode(), token.encode()):
                self._json(403, {"error": "missing or wrong lab token"})
                return
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                self._json(415, {"error": "send JSON"})
                return
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                self._json(413, {"error": "body too large"})
                return
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                self._json(400, {"error": "body is not JSON"})
                return
            if not isinstance(body, dict):
                self._json(400, {"error": "body must be a JSON object"})
                return
            self._run(lambda: route(api, body))

        def _static(self, path: str) -> None:
            root = STATIC.resolve()
            target = (root / path.lstrip("/")).resolve()
            if not target.is_relative_to(root):
                self._json(404, {"error": "not found"})
                return
            if not target.is_file():
                target = root / "index.html"
            if not target.is_file():
                self._json(404, {"error": "the page is not built; run `cd web && npm run build`"})
                return
            kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            self._send(200, target.read_bytes(), kind)

    return Handler


def serve(
    directory: Path, host: str = "127.0.0.1", port: int = 8766, *, lab_mode: bool = False
) -> None:
    loopback_only = host in {"127.0.0.1", "localhost", "::1"}
    if lab_mode and not loopback_only:
        raise TwinlogError("--lab only binds to loopback (127.0.0.1, localhost, ::1)")
    if not loopback_only:
        print(f"twinlog: serving on {host}; any Host name is accepted", file=sys.stderr)
    token = secrets.token_urlsafe(24) if lab_mode else None
    handler = make_handler(Api(directory, writable=lab_mode), port, loopback_only, token)
    httpd = ThreadingHTTPServer((host, port), handler)
    url = f"http://127.0.0.1:{port}/" + (f"#token={token}" if token else "")
    print(f"twinlog lab on {url}  (Ctrl+C to stop)", file=sys.stderr)
    with contextlib.suppress(KeyboardInterrupt):
        httpd.serve_forever()
