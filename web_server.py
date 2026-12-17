#!/usr/bin/env python3
"""Serve the Decision Lab and proxy live /v1/systemone calls.

  python3 web_server.py
  python3 web_server.py --port 8080 --host 127.0.0.1

Opens the static page in web/ and accepts:

  POST /api/systemone
  Header X-Upstream-Url:  base URL or full /v1/systemone URL
  Header Authorization:    optional, forwarded as-is, never logged

A base such as http://dgxspark:8000 or http://host:8000/v1 is completed to
/v1/systemone. A URL that already ends in /v1/systemone or /v1/decisions is
used as given. The browser stays on this origin, so NVIDIA's API and a
typical vLLM or NIM server do not have to send CORS headers.

The page also works with no proxy at all: open web/index.html and use
Simulated mode, or call a server that already allows this page's origin.
"""
import argparse
import json
import mimetypes
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

ROOT = Path(__file__).resolve().parent / "web"
MAX_BODY = 2_000_000


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def resolve_systemone(raw):
    """Complete a base URL or accept a full /v1/systemone URL."""
    text = (raw or "").strip()
    if not text or "\n" in text or "\r" in text:
        raise ValueError("Enter an http(s) URL.")
    parts = urlsplit(text)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        raise ValueError("Enter an http(s) URL with a host.")
    if parts.username or parts.password:
        raise ValueError("Put the API key in the key field, not in the URL.")
    path = parts.path[:-1] if parts.path.endswith("/") else parts.path
    lower = path.lower()
    if lower.endswith("/v1/systemone") or lower.endswith("/v1/decisions"):
        new_path = path
    elif lower.endswith("/v1"):
        new_path = path + "/systemone"
    elif path == "":
        new_path = "/v1/systemone"
    else:
        new_path = path + "/v1/systemone"
    return urlunsplit((parts.scheme.lower(), parts.netloc, new_path, parts.query, ""))


def _content_type(path):
    ext = Path(path).suffix.lower()
    explicit = {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".svg": "image/svg+xml",
        ".json": "application/json; charset=utf-8",
        ".txt": "text/plain; charset=utf-8",
    }
    if ext in explicit:
        return explicit[ext]
    guessed, _ = mimetypes.guess_type(str(path))
    return guessed or "application/octet-stream"


def _safe_file(url_path):
    rel = url_path.split("?", 1)[0].split("#", 1)[0]
    if rel in ("", "/"):
        rel = "/index.html"
    rel = rel.lstrip("/")
    if not rel or "\\" in rel:
        return None
    root = ROOT.resolve()
    candidate = (root / rel).resolve()
    if candidate != root and root not in candidate.parents:
        return None
    if candidate.is_file():
        return candidate
    return None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # BaseHTTPRequestHandler logs the request line. The proxy path logs
        # separately and never includes Authorization or the body.
        if self.path.startswith("/api/systemone"):
            return
        super().log_message(fmt, *args)

    def _send(self, code, body, content_type, extra=None):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.close_connection = True
        self.send_header("Connection", "close")
        if extra:
            for key, value in extra:
                self.send_header(key, value)
        self.end_headers()
        if getattr(self, "_head_only", False):
            return
        self.wfile.write(data)

    def _json(self, code, payload):
        self._send(code, json.dumps(payload), "application/json; charset=utf-8")

    def do_HEAD(self):
        self._head_only = True
        try:
            self.do_GET()
        finally:
            self._head_only = False

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/health":
            self._json(200, {"ok": True, "proxy": True})
            return
        if path.startswith("/api/"):
            self._json(404, {"error": "Not found."})
            return
        target = _safe_file(path)
        if target is None:
            self._json(404, {"error": "Not found."})
            return
        data = target.read_bytes()
        self._send(200, data, _content_type(target))

    def do_POST(self):
        if self.path.split("?", 1)[0] != "/api/systemone":
            self._json(404, {"error": "Not found."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"error": "Bad Content-Length."})
            return
        if length < 0 or length > MAX_BODY:
            self._json(413, {"error": "Request body is too large."})
            return
        raw_body = self.rfile.read(length) if length else b""
        upstream_raw = self.headers.get("X-Upstream-Url", "")
        try:
            upstream = resolve_systemone(upstream_raw)
        except ValueError as exc:
            self._json(400, {"error": str(exc)})
            return
        headers = {"Content-Type": self.headers.get("Content-Type", "application/json")}
        # Forward credentials without writing them to the log.
        auth = self.headers.get("Authorization")
        if auth:
            headers["Authorization"] = auth
        req = urllib.request.Request(upstream, data=raw_body, headers=headers, method="POST")
        host = urlsplit(upstream).netloc
        try:
            with _OPENER.open(req, timeout=120) as resp:
                status = resp.status
                payload = resp.read(MAX_BODY)
                ctype = resp.headers.get("Content-Type", "application/octet-stream")
        except urllib.error.HTTPError as exc:
            status = exc.code
            payload = exc.read(MAX_BODY)
            ctype = exc.headers.get("Content-Type", "application/octet-stream") if exc.headers else "application/octet-stream"
        except urllib.error.URLError as exc:
            print("proxy %s unreachable" % host, flush=True)
            self._json(502, {"error": "Could not reach the upstream host.", "detail": str(exc.reason)[:300]})
            return
        except Exception as exc:
            print("proxy %s failed" % host, flush=True)
            self._json(502, {"error": "The proxy could not complete the request.", "detail": type(exc).__name__})
            return
        print("proxy %s %s" % (host, status), flush=True)
        self._send(status, payload, ctype.split(";")[0] or "application/octet-stream")

    def do_OPTIONS(self):
        # Same-origin callers do not need CORS. Refuse to advertise the proxy
        # to other websites running in the user's browser.
        self._json(404, {"error": "Not found."})


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if not (ROOT / "index.html").is_file():
        raise SystemExit("Missing %s" % (ROOT / "index.html"))
    ThreadingHTTPServer.allow_reuse_address = True
    try:
        httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    except OSError as exc:
        raise SystemExit("Could not bind %s:%s (%s)" % (args.host, args.port, exc))
    print("Decision Lab  http://%s:%s/" % (args.host, args.port), flush=True)
    print("Proxy         POST /api/systemone   (Authorization is forwarded, not logged)", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
