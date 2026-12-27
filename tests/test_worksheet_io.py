"""Exercise the actual loopback and command-line contracts without a browser."""
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
import json
import socket
import subprocess
import sys
from threading import Thread
import unittest

from preparation.sample import example
from preparation.server import Handler
from preparation.sheet import MAX_BYTES


def run_cli(*args, stdin=b""):
    return subprocess.run([sys.executable, "-B", "-m", "preparation", *args],
                          input=stdin, capture_output=True, timeout=10)


class WorksheetIO(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.addClassCleanup(cls.server.server_close)
        worker = Thread(target=cls.server.serve_forever, daemon=True)
        worker.start()
        cls.addClassCleanup(worker.join)
        cls.addClassCleanup(cls.server.shutdown)

    def request(self, path, payload=None, status=200, **headers):
        conn = HTTPConnection(*self.server.server_address, timeout=5)
        try:
            body = json.dumps(payload).encode() if isinstance(payload, dict) else payload
            method = "GET" if body is None else "POST"
            conn.request(method, path, body, {"Content-Type": "application/json", **headers})
            response = conn.getresponse()
            self.assertEqual(response.status, status)
            self.assertEqual(response.getheader("Cache-Control"), "no-store")
            self.assertIn("frame-ancestors 'none'", response.getheader("Content-Security-Policy"))
            self.assertIsNone(response.getheader("Access-Control-Allow-Origin"))
            data = response.read()
            return json.loads(data) if response.getheader("Content-Type").startswith("application/json") else data
        finally:
            conn.close()

    def test_loopback_and_schema(self):
        self.assertIn(b"Persiapan kredit", self.request("/"))
        self.assertEqual(self.request("/fields")["sample"], example())
        for route in ("/app.css", "/app.js"):
            self.assertGreater(len(self.request(route)), 100)
        self.request("/not-a-file", status=404)
        self.request("/fields", status=403, Host="irrelevant.invalid")
        self.request("/prepare", b"{}", 403, Origin="https://irrelevant.invalid")
        self.request("/review", b"{}", 404)
        self.request("/open", b"{}", 400, **{"Content-Type": "text/plain"})

    def test_invalid_inputs_return_no_file_or_partial_result(self):
        data = {"draft": example(), "base": None, "expected": None}
        data["draft"]["plan"]["as_of"] = "2020-02-30"
        for raw in (b"", b"[]", b'{"a":0,"a":1}', b"NaN", b"1e600", b"\xff",
                    b" " * (MAX_BYTES + 1), data, {"extra": "refused"}, b"[" * 3000):
            with self.subTest(kind=type(raw), length=len(raw)):
                result = self.request("/prepare", raw, 400)
                self.assertEqual(set(result), {"state", "error"})
                self.assertEqual(result["state"], "INVALID_RUN")

    def test_size_boundary_replies_without_resetting_the_upload(self):
        raw = json.dumps({"draft": example(), "base": None, "expected": None}).encode()
        self.assertEqual(self.request("/prepare", raw.ljust(MAX_BYTES))["format"], "applicant-sheet/1")
        for delta in (1, 8192, MAX_BYTES + 17):
            with self.subTest(delta=delta):
                refused = self.request("/prepare", raw.ljust(MAX_BYTES + delta), 400)
                self.assertEqual(refused["error"]["code"], "SIZE")
                self.assertNotIn("result", refused)

    def test_short_body_cannot_be_accepted_as_a_complete_review(self):
        raw = json.dumps({"draft": example(), "base": None, "expected": None}).encode()
        conn = HTTPConnection(*self.server.server_address, timeout=3)
        try:
            conn.request("POST", "/prepare", raw, {"Content-Type": "application/json",
                                                  "Content-Length": str(len(raw) + 10)})
            conn.sock.shutdown(socket.SHUT_WR)
            response = conn.getresponse()
            self.assertEqual(response.status, 400)
            self.assertEqual(json.load(response)["error"]["code"], "INCOMPLETE_BODY")
        finally:
            conn.close()

    def test_browser_file_reopens_in_new_cli_process_and_back(self):
        form = example()
        form["budget"].update(cash=1200027)
        first = self.request("/prepare", {"draft": form, "base": None, "expected": None})
        self.assertEqual(first["result"]["cash"]["funding_margin_idr"], 27)
        raw = json.dumps(first).encode()
        opened = run_cli("open", "-", stdin=raw)
        self.assertEqual(opened.returncode, 0, opened.stderr)
        self.assertEqual(json.loads(opened.stdout), first)
        digest = first["versions"][-1]["digest"]
        result = run_cli("correct", "-", "--expect", digest, "--set",
                         '{"income.submitted":7820000}', stdin=opened.stdout)
        self.assertEqual(result.returncode, 0, result.stderr)
        revised = self.request("/open", result.stdout)
        self.assertEqual(revised["versions"][-1]["previous"], digest)
        self.assertEqual(revised["changes"][0]["field"], "income.submitted")
        self.assertEqual(revised["result"]["cash"], first["result"]["cash"])
        form["income"]["submitted"] = 7820000
        same = self.request("/prepare", {"draft": form, "base": first, "expected": digest})
        self.assertEqual(same, revised)
        failed = self.request("/prepare", {"draft": form, "base": revised, "expected": digest}, 400)
        self.assertEqual(failed["error"]["code"], "STALE_REVISION")
        changed = result.stdout.replace(b'"ABSTAIN"', b'"yes"')
        self.assertEqual(self.request("/open", changed, 400)["error"]["code"], "STALE_RESULT")
        duplicate = b'{"format":"wrong",' + result.stdout[1:]
        self.assertEqual(self.request("/open", duplicate, 400)["error"]["code"], "DUPLICATE_KEY")

    def test_cli_blank_example_error_and_stale(self):
        sample = run_cli("example")
        self.assertEqual(json.loads(sample.stdout), example())
        result = run_cli("review", "-", stdin=sample.stdout)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["result"]["target"]["route"], "R2")
        for failure, code in (
            (run_cli("review", "-", stdin=run_cli("blank").stdout), "MISSING_AS_OF"),
            (run_cli("correct", "-", "--expect", "old", "--set", '{"income.observed":1}',
                     stdin=result.stdout), "STALE_REVISION"),
            (run_cli("open", "-", stdin=b"not JSON"), "MALFORMED_JSON"),
        ):
            self.assertEqual(failure.returncode, 2)
            self.assertEqual(failure.stdout, b"")
            self.assertEqual(json.loads(failure.stderr)["error"]["code"], code)
