"""Temporary, loopback-only browser verification fixture; not application code.

Serve an immutable snapshot of the three UI files at a fresh URL, with no-store
headers and exact response fingerprints. No directory browsing or other files.
Run and verify only from the assigned TESTER worktree.
"""
import argparse
import hashlib
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
from urllib.parse import urlsplit
import uuid

ROOT = Path(__file__).resolve().parents[1]
ASSET_TYPES = {
    "index.html": "text/html; charset=utf-8",
    "styles.css": "text/css; charset=utf-8",
    "app.js": "application/javascript; charset=utf-8",
}
CACHE_CONTROL = "no-store, max-age=0"
PROBE_AGENT = "CBM-Preview-Probe/1"


def emit(**event):
    print(json.dumps(event, ensure_ascii=True), flush=True)


def fingerprint(body):
    return hashlib.sha256(body).hexdigest()


def load_assets(root):
    return {name: (root / name).read_bytes() for name in ASSET_TYPES}


def asset_name(prefix, request_path):
    path = request_path.partition("?")[0]
    if path.startswith(prefix):
        name = path[len(prefix):]
        if name in ASSET_TYPES:
            return name
    return None


def parse_preview_url(url):
    parsed = urlsplit(url)
    if (parsed.scheme != "http" or parsed.hostname != "127.0.0.1"
            or parsed.username is not None or parsed.password is not None
            or not parsed.port or parsed.query or parsed.fragment
            or not re.fullmatch(r"/task5-[0-9a-f]{32}/index\.html", parsed.path)):
        raise ValueError("Use the exact loopback preview URL printed by the server")
    return parsed.port, parsed.path.rsplit("/", 1)[0] + "/"


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        # Structured, allowlisted logging below; omit raw request/header data.
        pass

    def do_GET(self):
        self.respond(False)

    def do_HEAD(self):
        self.respond(True)

    def respond(self, head_only):
        name = asset_name(self.server.preview_prefix, self.path)
        path = self.path.partition("?")[0]
        if name is not None:
            status = 200
            body = self.server.preview_assets[name]
            content_type = ASSET_TYPES[name]
        elif path in ("/favicon.ico", self.server.preview_prefix + "favicon.ico"):
            status, body, content_type = 204, b"", "image/x-icon"
        else:
            status, body, content_type = 404, b"Not found\n", "text/plain; charset=utf-8"

        digest = fingerprint(body)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", CACHE_CONTROL)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Preview-Run", self.server.preview_run)
        self.send_header("X-Preview-Sha256", digest)
        if status != 204:
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if not head_only and status != 204:
            self.wfile.write(body)
        emit(event="response", run=self.server.preview_run, method=self.command,
             asset=name or ("favicon" if status == 204 else "unmatched"),
             client="probe" if self.headers.get("User-Agent") == PROBE_AGENT else "browser_or_other",
             status=status, size=len(body), sha256=digest)


def serve(port):
    assets = load_assets(ROOT)
    run = uuid.uuid4().hex
    with ThreadingHTTPServer(("127.0.0.1", port), PreviewHandler) as server:
        server.preview_assets = assets
        server.preview_run = run
        server.preview_prefix = "/task5-" + run + "/"
        actual_port = server.server_address[1]
        emit(event="ready", url=f"http://127.0.0.1:{actual_port}{server.preview_prefix}index.html",
             run=run, root=str(ROOT),
             assets={name: {"size": len(body), "sha256": fingerprint(body)}
                     for name, body in assets.items()})
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    emit(event="stopped", run=run)


def verify(url):
    port, prefix = parse_preview_url(url)
    run = prefix.removeprefix("/task5-").rstrip("/")
    for name, expected in load_assets(ROOT).items():
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.request("GET", prefix + name,
                         headers={"User-Agent": PROBE_AGENT, "Cache-Control": "no-cache"})
            response = conn.getresponse()
            body = response.read(len(expected) + 1)
            digest = fingerprint(expected)
            actual = fingerprint(body)
            ok = (response.status == 200 and body == expected
                  and response.getheader("X-Preview-Sha256") == digest
                  and response.getheader("X-Preview-Run") == run
                  and response.getheader("Cache-Control") == CACHE_CONTROL
                  and response.getheader("Content-Type") == ASSET_TYPES[name])
            emit(event="probe", asset=name, status=response.status,
                 expected_sha256=digest, response_sha256=actual,
                 response_run=response.getheader("X-Preview-Run"),
                 cache_control=response.getheader("Cache-Control"), ok=ok)
            if not ok:
                raise RuntimeError(f"Preview mismatch: {name}")
        finally:
            conn.close()
    emit(event="probe_complete", run=run, ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=0,
                        help="Loopback port, 0 selects a fresh available port")
    parser.add_argument("--verify", metavar="URL", help="Compare served bytes with this worktree")
    args = parser.parse_args()
    if args.verify:
        verify(args.verify)
    else:
        serve(args.port)


if __name__ == "__main__":
    main()
