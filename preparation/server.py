"""A stateless loopback transport. It never reads client-supplied paths."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import monotonic

from p2slice.wire import Invalid

from .fields import FACTS, FIELDS, exact
from .sample import example
from .sheet import MAX_BYTES, MAX_VERSIONS, encode, prepare, read_json, reopen

WEB = Path(__file__).with_name("web")
FILES = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
         "/app.css": ("app.css", "text/css")}


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def reject_oversize(self, size):
        # A close with unread bytes can reset the socket before a local client
        # finishes sending. Refuse first, then discard briefly in fixed chunks.
        self.close_connection = True
        self.reply(encode({"state": "INVALID_RUN", "error": Invalid("SIZE").error}), status=400)
        deadline = monotonic() + 1
        try:
            while size > 0:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    break
                self.connection.settimeout(remaining)
                chunk = self.rfile.read1(min(size, 65536))
                if not chunk:
                    break
                size -= len(chunk)
        except OSError:
            pass  # Rejection already sent. No review will be made.

    def log_message(self, *_):
        pass  # No activity or applicant records on disk.

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return (self.headers.get_all("Host") == [host]
                and self.headers.get_all("Origin", []) in ([], [f"http://{host}"]))

    def reply(self, content, kind="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; "
                         "frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self):
        if not self.allowed():
            self.reply(b"Forbidden", "text/plain", 403)
        elif self.path == "/fields":
            self.reply(encode({"fields": FIELDS, "facts": FACTS, "sample": example(),
                               "max_bytes": MAX_BYTES, "max_versions": MAX_VERSIONS}))
        elif self.path in FILES:
            filename, kind = FILES[self.path]
            self.reply((WEB / filename).read_bytes(), kind)
        else:
            self.reply(b"Not found", "text/plain", 404)

    def do_POST(self):
        if not self.allowed():
            self.reply(b"Forbidden", "text/plain", 403)
            return
        if self.path not in ("/prepare", "/open"):
            self.reply(b"Not found", "text/plain", 404)
            return
        try:
            lengths = self.headers.get_all("Content-Length", [])
            if (len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal()
                    or self.headers.get("Transfer-Encoding")
                    or self.headers.get_content_type() != "application/json"):
                raise Invalid("BAD_REQUEST")
            size = int(lengths[0])
            if size > MAX_BYTES:
                self.reject_oversize(size)
                return
            try:
                raw = self.rfile.read(size)
            except TimeoutError as exc:
                raise Invalid("INCOMPLETE_BODY") from exc
            if len(raw) != size:
                raise Invalid("INCOMPLETE_BODY")
            body = read_json(raw)
            if self.path == "/open":
                result = reopen(body)
            else:
                exact(body, ("draft", "base", "expected"), "request")
                result = prepare(body["draft"], body["base"], body["expected"])
            payload = encode(result)
        except (ValueError, RecursionError, OverflowError) as exc:
            error = exc.error if isinstance(exc, Invalid) else {"code": "BAD_INPUT"}
            self.reply(encode({"state": "INVALID_RUN", "error": error}), status=400)
            return
        self.reply(payload)


def run(port):
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
