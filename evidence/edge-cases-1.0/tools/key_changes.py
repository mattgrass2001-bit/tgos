#!/usr/bin/env python3
"""Keys that are lost, stolen and changed, and a registry that answers with old data (the edge cases 9.4 to 9.8), and the keys
since D-360: none for tested versions on GitHub, and one that counts only for the developer builds.

  sudo python3 key_changes.py BASE_ROOT        (the unpacked base: tools/unpack-base.py)

UNIT: two programs of the base read tiny images from a registry in this program: skopeo, which also downloads one, and bootc's own code for
`ostree-image-signed:` addresses (`ostree container image pull --check`), which asks for the manifest as a daily update does. They must agree.
The rule is the one that image/build/update-source.py writes into the image, and the real `tgos-update-rule` puts a version's keys in place at
its start. The keys are made here and are gone at the end. Nothing is installed and nothing starts: "starts" means that /etc gets the files of
the version, as ostree does it for files that nobody changed, and that `tgos-update-rule` runs.
"""
import base64
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.machinery import SourceFileLoader
from pathlib import Path

ROOT, REPO = Path(sys.argv[1]).resolve(), Path(__file__).resolve().parents[3]
T = Path(tempfile.mkdtemp(prefix="keys-"))
MAIN, SPARE, DEV = "tgos-updates.pub", "tgos-updates-backup.pub", "tgos-dev.pub"


def module(name, path):
    m = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, SourceFileLoader(name, str(path))))
    m.__loader__.exec_module(m)
    return m


sys.dont_write_bytecode = True
source, rule = module("source", REPO / "image/build/update-source.py"), module("rule", REPO / "image/files/usr/libexec/tgos/tgos-update-rule")
stick, attach = module("stick", REPO / "tools/update-keys.py"), module("attach", REPO / ".github/scripts/attach.py")
rule.log = lambda prio, msg: None


# --- a registry -----------------------------------------------------------------------------------------------------------------------
class Registry(BaseHTTPRequestHandler):
    blobs, tags, types = {}, {}, {}
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def answer(self, code, body=b"", **headers):
        self.send_response(code)
        for k, v in {"Content-Length": str(len(body)), "Docker-Distribution-Api-Version": "registry/2.0", **headers}.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v2/":
            return self.answer(200)
        name, kind, ref = re.fullmatch(r"/v2/(.+)/(blobs|manifests)/(.+)", self.path).groups()
        digest = ref if ref.startswith("sha256:") else self.tags.get(f"{name}:{ref}")
        if digest not in self.blobs:
            return self.answer(404, b'{"errors":[{"code":"MANIFEST_UNKNOWN","message":"unknown"}]}', Content_Type="application/json")
        return self.answer(200, self.blobs[digest], Docker_Content_Digest=digest, Content_Type=self.types.get(digest, "application/octet-stream"))

    do_HEAD = do_GET

    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.answer(202, Location=self.path.rstrip("/") + "/one", Range="0-0")

    def body(self):
        if self.headers.get("Transfer-Encoding") != "chunked":
            return self.rfile.read(int(self.headers.get("Content-Length") or 0))
        out = b""
        while size := int(self.rfile.readline().split(b";")[0], 16):
            out += self.rfile.read(size)
            self.rfile.readline()
        self.rfile.readline()
        return out

    parts = {}

    def do_PATCH(self):
        key = self.path.split("?")[0]
        self.parts[key] = data = self.body()
        self.answer(202, Location=key, Range=f"0-{max(len(data) - 1, 0)}")

    def do_PUT(self):
        data = self.body()
        if m := re.fullmatch(r"/v2/(.+)/manifests/(.+)", self.path):
            digest = "sha256:" + hashlib.sha256(data).hexdigest()
            self.types[digest] = self.headers["Content-Type"]
            self.tags[f"{m[1]}:{m[2]}"] = digest
        else:
            data = self.parts.pop(self.path.split("?")[0], b"") + data
            digest = "sha256:" + hashlib.sha256(data).hexdigest()
        self.blobs[digest] = data
        self.answer(201, Docker_Content_Digest=digest, Location=self.path)


server = ThreadingHTTPServer(("127.0.0.1", 0), Registry)
threading.Thread(target=server.serve_forever, daemon=True).start()
HOST = f"127.0.0.1:{server.server_port}"
NAME = "owner/tgos"


# --- the base's programs -----------------------------------------------------------------------------------------------------------------
def on_the_base(*args, pc=None):
    """In namespaces of its own: this program's folder is the base's /tmp, and with PC its two places in /etc are that PC's."""
    binds = [(T, "tmp")] + ([(pc.root / "etc/containers", "etc/containers"), (pc.root / "etc/pki/containers", "etc/pki/containers")] if pc else [])
    lines = [f"mount --bind '{a}' '{ROOT / b}'" for a, b in binds]
    lines += [f"mount -t proc proc '{ROOT}/proc'", f"mount --rbind /dev '{ROOT}/dev'", *(f"mount -t tmpfs tmpfs '{ROOT}/{d}'" for d in ("run", "var/tmp"))]
    return subprocess.run(["unshare", "-m", "-p", "-f", "sh", "-ec", "\n".join([*lines, f"exec chroot '{ROOT}' \"$@\""]), "sh", *args],
                          capture_output=True, text=True)


def skopeo(*args, pc=None):
    return on_the_base("/usr/bin/skopeo", *args, pc=pc)


def must(p):
    assert p.returncode == 0, p.stderr
    return p


KEYS = "ABCDEFG"
(T / "pass").write_text("only for this test\n")
for k in KEYS:
    must(skopeo("generate-sigstore-key", "--output-prefix", f"/tmp/{k}", "--passphrase-file", "/tmp/pass"))


def publish(version, ships, signed, tags, name=NAME, by_hand=False):
    """An image that names its version and holds the public keys SHIPS (main, spare, and since D-360 one for the developer builds), signed with each key of SIGNED. BY_HAND: skopeo gets
    no key. The signatures come from tools/update-keys.py, and .github/scripts/attach.py puts them next to the image, before it gets its tags."""
    d = T / f"image-{version}"
    if not d.exists():
        (d / "blobs/sha256").mkdir(parents=True)

        def blob(data):
            h = hashlib.sha256(data).hexdigest()
            (d / "blobs/sha256" / h).write_bytes(data)
            return {"digest": "sha256:" + h, "size": len(data)}
        layer = b"\0" * 1024 + version.encode().ljust(512, b"\0")
        cfg = {"architecture": "amd64", "os": "linux", "config": {"Labels": {"version": version, "ships": ships}},
               "rootfs": {"type": "layers", "diff_ids": ["sha256:" + hashlib.sha256(layer).hexdigest()]}}
        man = {"schemaVersion": 2, "mediaType": "application/vnd.oci.image.manifest.v1+json",
               "config": {"mediaType": "application/vnd.oci.image.config.v1+json", **blob(json.dumps(cfg).encode())},
               "layers": [{"mediaType": "application/vnd.oci.image.layer.v1.tar", **blob(layer)}]}
        index = {"schemaVersion": 2, "manifests": [{"mediaType": man["mediaType"], **blob(json.dumps(man).encode())}]}
        (d / "index.json").write_text(json.dumps(index))
        (d / "oci-layout").write_text('{"imageLayoutVersion": "1.0.0"}')
    src = f"oci:/tmp/image-{version}"
    if by_hand:
        copy = ("copy", "--quiet", "--dest-tls-verify=false", "--preserve-digests", "--policy", "/tmp/open.json")
        must(skopeo(*copy, src, f"docker://{HOST}/{name}:build-1"))
        digest, short, lists = Registry.tags[f"{name}:build-1"], name.split("/")[1], T / f"signatures-{version}"
        text = stick.signed_text(short, version, digest)
        keys = [stick.open_cosign(stick.COSIGN.search((T / f"{k}.private").read_bytes())[1], b"only for this test") for k in signed]
        doc = {"images": {short: {"digest": digest, "signatures": [{"payload": base64.b64encode(text).decode(), "signature": stick.sign(k, text)} for k in keys]}}}
        attach.attach(lists, attach.signatures(doc, short, digest), True)
        must(skopeo(*copy, f"dir:/tmp/{lists.name}", f"docker://{HOST}/{name}:{digest.replace(':', '-')}.sig"))
        signed = ""
    for tag in tags:
        for k in signed or [None]:
            sign = ["--sign-by-sigstore-private-key", f"/tmp/{k}.private", "--sign-passphrase-file", "/tmp/pass"] if k else []
            must(skopeo("--policy", "/tmp/open.json", "--registries.d", "/tmp/rd", "copy", "--quiet", "--dest-tls-verify=false", "--preserve-digests", *sign, src,
                        f"docker://{HOST}/{name}:{tag}"))


(T / "open.json").write_text('{"default": [{"type": "insecureAcceptAnything"}]}')
(T / "rd").mkdir()
SRC = {"namespace": f"{HOST}/owner", "keys": [f"/etc/pki/containers/{MAIN}", f"/etc/pki/containers/{SPARE}"]}
OWN_DEV = SRC | {"dev": {"desktop": f"{HOST}/{NAME}-dev", "nvidia-open": f"{HOST}/{NAME}-nvidia-dev", "keys": [f"/etc/pki/containers/{DEV}"]}}
stick.NAMESPACE = SRC["namespace"]
(T / "rd/tgos.yaml").write_text(source.registries(SRC))
BASE_POLICY = json.loads((ROOT / "etc/containers/policy.json").read_text())


# --- a PC ---------------------------------------------------------------------------------------------------------------------------------
class Pc:
    def __init__(self, version, ships):
        self.root = Path(tempfile.mkdtemp(prefix="pc-", dir=T))
        self.loaded = None
        self.starts(version, ships)

    def starts(self, version, ships):
        self.version, src = version, OWN_DEV if len(ships) == 3 else SRC
        for top in ("etc", "usr/etc"):
            pki, containers = self.root / top / "pki/containers", self.root / top / "containers"
            shutil.rmtree(self.root / top, ignore_errors=True)
            pki.mkdir(parents=True)
            containers.mkdir(parents=True)
            for name, k in zip((MAIN, SPARE, DEV), ships):
                (pki / name).write_bytes((T / f"{k}.pub").read_bytes())
            (containers / "policy.json").write_text(json.dumps(source.with_rules(BASE_POLICY, src)))
            shutil.copytree(T / "rd", containers / "registries.d")
        (self.root / "rules.json").write_text(json.dumps(source.rules_for(src)))
        rule.RULES, rule.POLICY, rule.FROM_IMAGE = self.root / "rules.json", self.root / "etc/containers/policy.json", self.root / "usr/etc/containers/policy.json"
        rule.ETC, rule.IMAGE_ETC, rule.ROOTS_OWN = self.root / "etc", self.root / "usr/etc", self.root / "none"
        assert not rule.main()

    def updates(self, tag=":stable", name=NAME):
        """What an update from TAG does, by both programs: the version that is loaded, or why nothing is."""
        ours, bootc = self.with_skopeo(tag, name), self.with_bootc(tag, name)
        same = ours == bootc if ours.startswith("loaded") else bootc.startswith("refused") and (NO_KEY not in ours or "None of the signatures were accepted" in bootc)
        return ours if same else f"NOT THE SAME: skopeo {ours}; bootc {bootc}"

    def with_bootc(self, tag, name):
        (T / "manifest").unlink(missing_ok=True)
        p = on_the_base("/usr/bin/ostree", "container", "image", "pull", "--quiet", "--insecure-skip-tls-verification", "--check", "/tmp/manifest", "/tmp/repo",
                        f"ostree-image-signed:docker://{HOST}/{name}{tag}", pc=self)
        if p.returncode:
            return "refused: " + p.stderr.strip()
        return "loaded " + json.loads(Registry.blobs[json.loads((T / "manifest").read_text())["config"]["digest"]])["config"]["Labels"]["version"]

    def with_skopeo(self, tag, name):
        out = T / "loaded"
        shutil.rmtree(out, ignore_errors=True)
        p = skopeo("copy", "--quiet", "--src-tls-verify=false", "--remove-signatures", f"docker://{HOST}/{name}{tag}", "oci:/tmp/loaded:x", pc=self)
        if p.returncode:
            return "refused: " + re.sub(r"^.*?(Source image rejected|initializing source|reading manifest)", r"\1", p.stderr.strip().split("\n")[-1])[:150].rstrip('"')

        def blob(d):
            return json.loads((out / "blobs/sha256" / d["digest"][7:]).read_text())
        config = blob(blob(json.loads((out / "index.json").read_text())["manifests"][0])["config"])
        self.loaded = config["config"]["Labels"]
        return f"loaded {self.loaded['version']}"


bad = 0
REFUSED, NO_KEY = "refused: Source image rejected", "refused: Source image rejected: None of the signatures were accepted"
WRONG = REFUSED + ": cryptographic signature verification failed"          # skopeo's words when there is only one signature, and it is of another key


def expect(what, got, want):
    global bad
    ok = got.startswith(want)
    bad += not ok
    print(f"{'ok ' if ok else 'BAD'} {what}\n      {got}", flush=True)


must(on_the_base("/usr/bin/ostree", "init", "--repo=/tmp/repo", "--mode=bare-user"))
print(must(skopeo("--version")).stdout.strip() + " and " + must(on_the_base("/usr/bin/bootc", "--version")).stdout.strip(), "of the base. A, B, C, D are keys; \"AB\" is a version that ships A as its main key and B as the spare.\n")

print("== 9.4, 9.5: the main key A is lost, and the spare B signs for the first time")
publish("1", "AB", "A", ["1", "stable"])
pc = Pc("1", "AB")
expect("a PC with version 1 (AB) and an update signed with A", pc.updates(), "loaded 1")
publish("2", "BC", "B", ["2", "stable"])
expect("version 2 (BC), signed with the spare B alone", pc.updates(), "loaded 2")
pc.starts("2", "BC")
publish("3", "BC", "B", ["3", "stable"])
expect("after its start, version 3 signed with B, the main key now", pc.updates(), "loaded 3")

print("\n== 9.6: a key is revoked")
publish("2a", "AB", "A", ["2a", "thief"])
expect("the PC with version 2 (BC) and an image signed with the old key A", pc.updates(":thief"), NO_KEY)
old = Pc("1", "AB")
expect("a PC with version 1 loads 2a (AB), signed with A", old.updates(":2a"), "loaded 2a")
old.starts("2a", "AB")
expect("... A is revoked now. The loaded version starts, for nothing checks it again, and takes the next one, signed with B", old.updates(), "loaded 3")
old.starts("3", "BC")
expect("... from then on A is refused", old.updates(":thief"), NO_KEY)
back = Pc("3", "BC")
back.starts("1", "AB")
expect("a PC with version 3 goes back to version 1, and trusts the revoked key A again as long as that version runs", back.updates(":thief"), "loaded 2a")

print("\n== 9.7: a PC was off during two changes of keys")
publish("4", "CD", "C", ["4", "stable"])
expect("a PC with version 3 (BC) takes version 4 (CD), signed with C", Pc("3", "BC").updates(), "loaded 4")
off = Pc("1", "AB")
expect("a PC with version 1 (AB) does not", off.updates(), NO_KEY)
expect("... by its number it still gets version 3 (BC), signed with B", off.updates(":3"), "loaded 3")
off.starts("3", "BC")
expect("... and from there version 4", off.updates(), "loaded 4")
publish("5", "CD", "CB", ["5", "stable"])
expect("a version signed with C and with B too: the PC with version 1 (AB)", Pc("1", "AB").updates(), "loaded 5")
expect("... a PC with version 3 (BC)", Pc("3", "BC").updates(), "loaded 5")
expect("... a PC with version 4 (CD)", Pc("4", "CD").updates(), "loaded 5")

print("\n== 9.8: a registry that answers with old data")
now = Pc("5", "CD")
Registry.tags[f"{NAME}:stable"] = Registry.tags[f"{NAME}:4"]
expect("the tag leads to version 4 again, which the PC's keys accept (KI-11)", now.updates(), "loaded 4")
Registry.tags[f"{NAME}:stable"] = Registry.tags[f"{NAME}:1"]
expect("the tag leads to version 1 again, signed with a revoked key", now.updates(), NO_KEY)
five = Registry.tags[f"{NAME}:5"]
signature = f"{NAME}:{five.replace(':', '-')}.sig"
Registry.tags[f"{NAME}:stable"] = five
kept = Registry.tags.pop(signature)
expect("the image is there and its signature is not", now.updates(), REFUSED)
Registry.tags[signature] = Registry.tags[f"{NAME}:{Registry.tags[f'{NAME}:4'].replace(':', '-')}.sig"]
expect("the signature of version 4 stands at version 5", now.updates(), REFUSED)
Registry.tags[signature] = kept
good, Registry.blobs[five] = Registry.blobs[five], Registry.blobs[Registry.tags[f"{NAME}:4"]]
expect("the tag leads to version 4's data under version 5's digest: what counts is the data, as if the tag led to 4", now.updates(), "loaded 4")
expect("version 5 is asked for by its digest, and version 4's data comes", now.updates("@" + five), "refused")
Registry.blobs[five] = good[:-20]
expect("half a manifest", now.updates(), "refused")
Registry.blobs[five] = good
expect("the right answers again", now.updates(), "loaded 5")

print("\n== D-360: no key for tested versions on GitHub. A and B are the keys of 0.1.6 to 0.1.10; the version after them ships E, F and G, and G is only for the developer builds")
A_DEV = NAME + "-dev"
publish("10", "AB", "A", ["10", "stable"])
publish("20", "EFG", "EA", ["20", "stable"], by_hand=True)
pc = Pc("10", "AB")
expect("a PC with version 10 (AB) and version 20, signed by hand with E, and with A too", pc.updates(), "loaded 20")
pc.starts("20", "EFG")
expect("... after its start the same version again", pc.updates(), "loaded 20")
publish("21", "EFG", "E", ["21", "stable"], by_hand=True)
expect("... and version 21, signed with E alone", pc.updates(), "loaded 21")
expect("a PC with version 10 does not get version 21, so A has to sign along", Pc("10", "AB").updates(), WRONG)
publish("22", "EFG", "F", ["22", "stable"], by_hand=True)
expect("version 22, signed with the new spare F", pc.updates(), "loaded 22")
publish("66", "AB", "A", ["66", "stable"])
expect("a thief has A, the key that was on GitHub, and signs version 66: a PC with version 20", pc.updates(), NO_KEY)
expect("... a PC with version 10 still takes it", Pc("10", "AB").updates(), "loaded 66")
Registry.tags[f"{NAME}:stable"] = Registry.tags[f"{NAME}:10"]
expect("version 20 is withdrawn, and the tag leads to version 10 again: a PC with version 20 cannot take it (D-362)", pc.updates(), NO_KEY)
expect("... a PC with version 10 can", Pc("10", "AB").updates(), "loaded 10")
publish("23", "EFG", "EA", ["23", "stable"], by_hand=True)
expect("version 23, the content of version 10 with a higher number and the new keys, signed with E and A: a PC with version 20", pc.updates(), "loaded 23")
expect("... a PC with version 10", Pc("10", "AB").updates(), "loaded 23")
publish("67", "EFG", "G", ["67", "stable"])
expect("a thief has G, the key for developer builds, and signs version 67 as a tested version: a PC with version 20", pc.updates(), NO_KEY)
expect("... a PC with version 10", Pc("10", "AB").updates(), NO_KEY)
publish("d1", "EFG", "GA", ["latest"], name=A_DEV)
expect("the first developer build with these keys, signed with G and A: a PC on an older developer build (AB)", Pc("10", "AB").updates(":latest", A_DEV), "loaded d1")
expect("... a PC with version 20", pc.updates(":latest", A_DEV), "loaded d1")
publish("d2", "EFG", "G", ["latest"], name=A_DEV)
expect("the next one, signed with G alone: a PC with version 20", pc.updates(":latest", A_DEV), "loaded d2")
expect("... a PC with version 10 does not get it, and has to take the tested version first", Pc("10", "AB").updates(":latest", A_DEV), WRONG)
d2 = Registry.tags[f"{A_DEV}:latest"]
sig = d2.replace(":", "-") + ".sig"
Registry.tags[f"{NAME}:stable"], Registry.tags[f"{NAME}:{sig}"] = d2, Registry.tags[f"{A_DEV}:{sig}"]
expect("that developer build with its signature under the address of the tested versions", pc.updates(), WRONG)
Registry.tags[f"{NAME}:stable"] = Registry.tags[f"{NAME}:21"]
expect("... and version 21 there again", pc.updates(), "loaded 21")

server.shutdown()
for f in T.glob("*.private"):
    f.unlink()
print(f"\n{'all as expected' if not bad else f'{bad} NOT as expected'}")
sys.exit(bool(bad))
