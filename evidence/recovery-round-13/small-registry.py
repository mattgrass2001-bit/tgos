"""A registry for update-store.sh, for reading only: the folder of its first argument holds one OCI folder for each version, and `tgos:VERSION` or `tgos@DIGEST` is served from it.
Without the layers that the file `missing` in that folder names: a load that breaks off."""
import http.server
import json
import re
import sys
from pathlib import Path

IMAGES = Path(sys.argv[1])


class Registry(http.server.BaseHTTPRequestHandler):
    def do_GET(self, body=True):
        what, kind = self.path.rsplit("/", 1)[1], "application/octet-stream"
        if what.startswith("sha256:"):
            missing = IMAGES / "missing"
            path = None if missing.exists() and what in missing.read_text() else next(iter(IMAGES.glob(f"*/blobs/sha256/{what[7:]}")), None)
        else:
            what = "0.9.1" if what == "stable" else what
            index = IMAGES / what / "index.json"
            what = json.loads(index.read_text())["manifests"][0]["digest"] if re.fullmatch(r"[0-9.]+", what) and index.exists() else ""
            path = IMAGES / f"{self.path.rsplit(':', 1)[-1].rsplit('/', 1)[-1].replace('stable', '0.9.1')}/blobs/sha256/{what[7:]}" if what else None
        data = path.read_bytes() if path else b""
        if "/manifests/" in self.path:
            kind = "application/vnd.oci.image.manifest.v1+json"
        self.send_response(200 if path or self.path == "/v2/" else 404)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(data))), ("Docker-Content-Digest", what)):
            self.send_header(name, value)
        self.end_headers()
        if body:
            self.wfile.write(data)

    def do_HEAD(self):
        self.do_GET(body=False)

    def log_message(self, *_):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", 5055), Registry).serve_forever()
