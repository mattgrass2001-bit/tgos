"""Independent check of one entry of data/reference/boot-files.json (review of K-10, E-211).

Written by the reviewer without tools/bootfiles.py, tools/refvalues.py or src/tgos/policy/authenticode.py:
  * its own PE/COFF Authenticode image hash (Microsoft "Windows Authenticode Portable Executable Signature Format",
    section "Calculating the PE Image Hash"), cross-checked first against a shim binary whose Authenticode digest
    data/reference/shim-allowlist.json names (self-test below);
  * its own anonymous ghcr.io pull: token, manifest (digest checked), config (digest checked), every layer streamed with
    its compressed bytes hashed against the manifest's digest; nothing is stored on disk.

Usage (from anywhere; the downloaded bytes are data only, never executed):
  python3 -I stream_check.py selftest REPO_ROOT
  python3 -I stream_check.py image REPO IMAGE_DIGEST      e.g. mattgrass2001-bit/tgos-nvidia sha256:aa0e...
Prints one JSON object.
"""
import gzip
import hashlib
import io
import json
import struct
import subprocess
import sys
import tarfile
import threading
import urllib.request


def pe_image_hash(buf: bytes) -> str:
    """Authenticode image hash, written from the Microsoft PE signature specification:
    1. hash the headers up to the CheckSum field; skip CheckSum (4 bytes);
    2. hash up to the Certificate Table data directory entry; skip it (8 bytes);
    3. hash the rest of the headers (to SizeOfHeaders);
    4. hash every section with SizeOfRawData > 0 in order of PointerToRawData;
    5. hash any data after the last section except the attribute certificate table (its size from the directory)."""
    e_lfanew = int.from_bytes(buf[0x3C:0x40], "little")
    assert buf[:2] == b"MZ" and buf[e_lfanew:e_lfanew + 4] == b"PE\x00\x00", "not PE"
    coff = e_lfanew + 4
    n_sections = int.from_bytes(buf[coff + 2:coff + 4], "little")
    opt_size = int.from_bytes(buf[coff + 16:coff + 18], "little")
    opt = coff + 20
    magic = int.from_bytes(buf[opt:opt + 2], "little")
    checksum_at = opt + 64                                   # same offset in PE32 and PE32+
    ddir = opt + (112 if magic == 0x20B else 96)             # data directories
    n_rva = int.from_bytes(buf[ddir - 4:ddir], "little")
    size_of_headers = int.from_bytes(buf[opt + 60:opt + 64], "little")
    h = hashlib.sha256()
    if n_rva > 4:
        cert_entry = ddir + 4 * 8
        cert_off, cert_size = struct.unpack("<II", buf[cert_entry:cert_entry + 8])
        h.update(buf[:checksum_at])
        h.update(buf[checksum_at + 4:cert_entry])
        h.update(buf[cert_entry + 8:size_of_headers])
    else:
        cert_size = 0
        h.update(buf[:checksum_at])
        h.update(buf[checksum_at + 4:size_of_headers])
    table = opt + opt_size
    secs = []
    for i in range(n_sections):
        s = buf[table + 40 * i:table + 40 * (i + 1)]
        raw_size, raw_ptr = struct.unpack("<II", s[16:24])
        if raw_size:
            secs.append((raw_ptr, raw_size))
    done = size_of_headers
    for ptr, size in sorted(secs):
        h.update(buf[ptr:ptr + size])
        done += size
    rest = len(buf) - done - cert_size
    if rest > 0:
        h.update(buf[done:done + rest])
    return h.hexdigest()


def selftest(repo_root: str) -> dict:
    out = {}
    allow = json.load(open(f"{repo_root}/data/reference/shim-allowlist.json"))
    by_file = {f["sha256"]: e["authenticode_sha256"] for e in allow["entries"] for f in e.get("files", [])}
    for name in ("fedora-45-shim-x64-16.1-7.shimx64.efi.gz",):
        data = gzip.decompress(open(f"{repo_root}/tests/fixtures/shim/{name}", "rb").read())
        fsha = hashlib.sha256(data).hexdigest()
        out[name] = {"file_sha256": fsha, "mine": pe_image_hash(data), "allowlist": by_file.get(fsha)}
        out[name]["agree"] = out[name]["mine"] == out[name]["allowlist"]
    return out


def get(url, token=None, accept=None):
    hdr = {"User-Agent": "review-script"}
    if token:
        hdr["Authorization"] = "Bearer " + token
    if accept:
        hdr["Accept"] = accept
    return urllib.request.urlopen(urllib.request.Request(url, headers=hdr), timeout=900)


class Tee(io.RawIOBase):
    """Hash every compressed byte on its way to the decompressor."""
    def __init__(self, src, h):
        self.src, self.h = src, h

    def readable(self):
        return True

    def readinto(self, b):
        data = self.src.read(len(b))
        self.h.update(data)
        b[:len(data)] = data
        return len(data)


def image(repo: str, digest: str) -> dict:
    token = json.load(get(f"https://ghcr.io/token?scope=repository:{repo}:pull"))["token"]
    accept = "application/vnd.oci.image.manifest.v1+json, application/vnd.docker.distribution.manifest.v2+json"
    body = get(f"https://ghcr.io/v2/{repo}/manifests/{digest}", token, accept).read()
    assert "sha256:" + hashlib.sha256(body).hexdigest() == digest, "manifest digest"
    man = json.loads(body)
    cfg = get(f"https://ghcr.io/v2/{repo}/blobs/{man['config']['digest']}", token).read()
    assert "sha256:" + hashlib.sha256(cfg).hexdigest() == man["config"]["digest"], "config digest"
    hist = [x for x in json.loads(cfg)["history"] if not x.get("empty_layer")]
    assert len(hist) == len(man["layers"]), "history/layers"
    # Unlike the tool, look at the label only to choose which layers to stream, then report every layer streamed and
    # every vmlinuz/initramfs.img path found in it (also nested ones), so that nothing is filtered silently.
    pick = [(x.get("created_by", "") + " " + x.get("comment", ""), L) for x, L in zip(hist, man["layers"])
            if "kernel" in (x.get("created_by", "") + x.get("comment", "")) or "initramfs" in
            (x.get("created_by", "") + x.get("comment", ""))]
    result = {"repo": repo, "digest": digest, "layers_total": len(man["layers"]), "layers": [], "files": []}
    for label, L in pick:
        h = hashlib.sha256()
        resp = get(f"https://ghcr.io/v2/{repo}/blobs/{L['digest']}", token)
        mt = L.get("mediaType", "")
        if mt.endswith("zstd"):
            p = subprocess.Popen(["zstd", "-dcq"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)

            def pump():
                for chunk in iter(lambda: resp.read(1 << 20), b""):
                    h.update(chunk)
                    p.stdin.write(chunk)
                p.stdin.close()
            t = threading.Thread(target=pump)
            t.start()
            stream = p.stdout
        else:
            stream = io.BufferedReader(Tee(resp, h), 1 << 20)
            p = t = None
        mode = "r|" if mt.endswith("zstd") else "r|*"
        with tarfile.open(fileobj=stream, mode=mode) as tar:
            for m in tar:
                base = m.name.rsplit("/", 1)[-1]
                if base in ("vmlinuz", "initramfs.img") or base.startswith(("vmlinuz-", "initramfs-")):
                    rec = {"path": m.name, "type": "file" if m.isfile() else ("link" if m.issym() or m.islnk() else "other")}
                    if m.isfile():
                        data = tar.extractfile(m).read()
                        rec.update(size=len(data), sha256=hashlib.sha256(data).hexdigest())
                        if base.startswith("vmlinuz"):
                            rec["authenticode_sha256"] = pe_image_hash(data)
                    else:
                        rec["linkname"] = m.linkname
                    result["files"].append(rec)
        if p is not None:
            while p.stdout.read(1 << 20):
                pass
            t.join()
            assert p.wait() == 0, "zstd"
        else:
            while stream.read(1 << 20):
                pass
        ok = "sha256:" + h.hexdigest() == L["digest"]
        result["layers"].append({"label": label.strip()[:100], "digest": L["digest"], "mediaType": mt, "digest_ok": ok})
        assert ok, "layer digest"
    return result


if __name__ == "__main__":
    if sys.argv[1] == "selftest":
        print(json.dumps(selftest(sys.argv[2]), indent=1))
    else:
        print(json.dumps(image(sys.argv[2], sys.argv[3]), indent=1))
