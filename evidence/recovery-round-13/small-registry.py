"""A registry for update-store.sh, for reading only: the folder of its first argument holds one OCI folder for each version, and `tgos:VERSION` or `tgos@DIGEST` is served from it.
Without the layers that the file `missing` in that folder names: a load that breaks off.
`small-registry.py add IMAGE NAME CONTENT` puts a layer with that one file on top of the version in the OCI folder IMAGE, as a build does."""
import gzip
import hashlib
import http.server
import io
import json
import re
import sys
import tarfile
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


def add(image, name, content):
    def blob(data):
        (image / "blobs/sha256" / (sha := hashlib.sha256(data).hexdigest())).write_bytes(data)
        return {"digest": f"sha256:{sha}", "size": len(data)}

    def read(what):
        return json.loads((image / "blobs/sha256" / what["digest"][7:]).read_bytes())
    tar = io.BytesIO()
    with tarfile.open(fileobj=tar, mode="w") as t:
        for part in [str(x) for x in reversed(Path(name).parents)][1:]:
            (folder := tarfile.TarInfo(part)).type, folder.mode = tarfile.DIRTYPE, 0o755
            t.addfile(folder)
        (file := tarfile.TarInfo(name)).size = len(content)
        t.addfile(file, io.BytesIO(content.encode()))
    index = json.loads((image / "index.json").read_text())
    config = read((manifest := read(index["manifests"][0]))["config"])
    config["rootfs"]["diff_ids"].append(f"sha256:{hashlib.sha256(tar.getvalue()).hexdigest()}")
    config.get("history", []).append({"created_by": "add"})
    manifest["layers"].append(blob(gzip.compress(tar.getvalue(), mtime=0)) | {"mediaType": "application/vnd.oci.image.layer.v1.tar+gzip"})
    manifest["config"] |= blob(json.dumps(config).encode())
    index["manifests"][0] |= blob(json.dumps(manifest).encode())
    (image / "index.json").write_text(json.dumps(index))


if sys.argv[1] == "add":
    sys.exit(add(Path(sys.argv[2]), *sys.argv[3:]))
http.server.ThreadingHTTPServer(("127.0.0.1", 5055), Registry).serve_forever()
