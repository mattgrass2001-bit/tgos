#!/usr/bin/env python3
"""A small registry for the update cases, with faults on request. LAB ONLY: it answers a VM of this machine as if it were ghcr.io.

  registry.py STORE PORT CONTROL-PORT CERT KEY

STORE/blobs/sha256/HEX      every blob and manifest, each under its own digest (skopeo copy --dest-shared-blob-dir)
STORE/tags.json             {"OWNER/NAME": {"TAG": "sha256:..."}}

LAB_LISTEN is the address to listen on (127.0.0.1). The VM's name for 10.0.2.2 is ghcr.io, and only that VM knows the certificate's CA. What is served are the published images with their
published signatures, so the VM's own rule for signatures judges them. Nothing outside the machine is asked or changed.

CONTROL-PORT (plain HTTP on 127.0.0.1): GET / gives the state and the log since the last GET; POST a JSON object to change
  tags     {"OWNER/NAME": {"TAG": "sha256:..."}}     merged into the tags
  down     true: every connection is closed at once          status   500: every answer is this error; 0: none
  cut_at   N: after N more bytes of blobs every connection is closed, as when a cable is pulled; null: no limit
  hold_at  N: after N more bytes of blobs nothing more is sent, but the connections stay; null: go on
  rate     bytes per second and connection; 0: no limit
"""
import http.server
import json
import os
import re
import ssl
import sys
import threading
import time
from pathlib import Path

STORE = Path(sys.argv[1])
TAGS = STORE / "tags.json"
LOCK = threading.Lock()
STATE = {"down": False, "status": 0, "cut_at": None, "hold_at": None, "rate": 0, "sent": 0}
LOG: list[str] = []


def say(text: str) -> None:
    with LOCK:
        LOG.append(f"{time.time():.1f} {text}")
        del LOG[:-5000]


class Cut(Exception):
    pass


class Registry(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 900

    def log_message(self, *_):
        pass

    def answer(self, code: int, headers: dict, body: bytes = b"") -> None:
        self.send_response(code)
        for k, v in {"Docker-Distribution-Api-Version": "registry/2.0", "Content-Length": str(len(body)), **headers}.items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            if STATE["down"]:
                raise Cut
            self.serve()
        except (Cut, OSError) as exc:
            say(f"{self.command} {self.path[:110]} connection closed ({type(exc).__name__})")
            self.close_connection = True
            try:
                self.connection.close()
            except OSError:
                pass

    def serve(self):
        if STATE["status"]:
            say(f"{self.command} {self.path[:110]} {STATE['status']}")
            return self.answer(STATE["status"], {}, b"{}")
        if self.path.rstrip("/") == "/v2":
            return self.answer(200, {})
        m = re.fullmatch(r"/v2/([a-z0-9/_.-]+)/(manifests|blobs)/([A-Za-z0-9:._-]+)", self.path.split("?")[0])
        if not m:
            return self.answer(404, {}, b"{}")
        name, kind, ref = m.groups()
        digest = ref if ref.startswith("sha256:") else json.loads(TAGS.read_text()).get(name, {}).get(ref)
        path = STORE / "blobs/sha256" / digest[7:] if digest and re.fullmatch(r"sha256:[0-9a-f]{64}", digest) else None
        if path is None or not path.exists():
            say(f"{self.command} {name} {ref[:24]} 404")
            return self.answer(404, {"Content-Type": "application/json"}, b'{"errors":[{"code":"MANIFEST_UNKNOWN"}]}')
        if kind == "manifests":
            body = path.read_bytes()
            say(f"{self.command} {name}:{ref[:24]} {digest[:19]}")
            return self.answer(200, {"Content-Type": json.loads(body).get("mediaType") or "application/vnd.oci.image.manifest.v1+json",
                                     "Docker-Content-Digest": digest}, body)
        size, start = path.stat().st_size, 0
        r = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
        if r:
            start = int(r[1])
        self.send_response(206 if r else 200)
        if r:
            self.send_header("Content-Range", f"bytes {start}-{size - 1}/{size}")
        self.send_header("Content-Length", str(size - start))
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Docker-Content-Digest", digest)
        self.end_headers()
        if self.command == "HEAD":
            return None
        say(f"GET blob {digest[7:19]} {size - start}")
        with path.open("rb") as f:
            f.seek(start)
            while part := f.read(256 << 10):
                with LOCK:
                    STATE["sent"] += len(part)
                    cut = STATE["cut_at"] is not None and STATE["sent"] >= STATE["cut_at"]
                if cut or STATE["down"]:
                    raise Cut
                while STATE["hold_at"] is not None and STATE["sent"] >= STATE["hold_at"]:
                    time.sleep(0.2)
                    if STATE["down"]:
                        raise Cut
                self.wfile.write(part)
                if STATE["rate"]:
                    time.sleep(len(part) / STATE["rate"])


class Control(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, what) -> None:
        body = json.dumps(what).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        with LOCK:
            log, LOG[:] = LOG[:], []
        self.reply({**STATE, "tags": json.loads(TAGS.read_text()), "log": log})

    def do_POST(self):
        new = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "tags" in new:
            tags = json.loads(TAGS.read_text())
            for name, more in new.pop("tags").items():
                tags.setdefault(name, {}).update(more)
            tmp = TAGS.with_suffix(".new")
            tmp.write_text(json.dumps(tags, indent=1))
            tmp.replace(TAGS)
        unknown = set(new) - set(STATE)
        with LOCK:
            for k in ("cut_at", "hold_at"):
                if new.get(k) is not None:
                    new[k] += STATE["sent"]                  # "N more bytes"
            STATE.update({k: v for k, v in new.items() if k in STATE})
        self.reply({"unknown": sorted(unknown), **STATE})


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        pass


if __name__ == "__main__":
    TAGS.exists() or TAGS.write_text("{}")
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(sys.argv[4], sys.argv[5])
    front = Server((os.environ.get("LAB_LISTEN", "127.0.0.1"), int(sys.argv[2])), Registry)
    front.socket = tls.wrap_socket(front.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=front.serve_forever, daemon=True).start()
    Server(("127.0.0.1", int(sys.argv[3])), Control).serve_forever()
