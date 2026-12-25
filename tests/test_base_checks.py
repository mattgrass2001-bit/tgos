"""The Bazzite base: taken only with Universal Blue's signature, and stopped by the build if it gives input devices away, takes protected kernel parameters away, or brings
parameters that spoil the protected mode (evidence/fixes/real-pc/base)."""
from __future__ import annotations

import base64
import hashlib
import http.server
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest
import yaml
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat, load_pem_public_key

from test_bootentries import OGC_CONFIG, _gen_kargs
from test_update_source import FILES, GITHUB, JOBS, REPO, bazzite_root, linux, module

BASES = REPO / "lab/bases.sh"
KEY = REPO / "lab/ublue-os.pub"
DESKTOP, NVIDIA = (re.search(rf"^{v}=(?:\"\$\{{NVIDIA_BASE:-)?(ghcr\.io/ublue-os/[\w-]+@sha256:[0-9a-f]{{64}})", BASES.read_text(), re.M)[1] for v in ("DESKTOP_BASE", "NVIDIA_BASE"))


# --- who made the base ------------------------------------------------------------------------------------------------------------------------------------------------------
def sha(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


class Registry:
    """A registry on this machine with one tiny image per name, signed the way cosign does it for Universal Blue: the signature is an image of its own, with a tag made from the
    digest."""
    def __init__(self):
        self.blobs, self.manifests, self.asked = {}, {}, []
        outer = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                outer.asked.append(self.path)
                m = re.fullmatch(r"/v2/(.+)/(manifests|blobs)/([^/]+)", self.path)
                data = None if not m else outer.blobs.get(m[3]) if m[2] == "blobs" else outer.manifests.get((m[1], m[3]))
                self.send_response(200 if data is not None or self.path == "/v2/" else 404)
                self.send_header("Content-Length", str(len(data or b"")))
                self.send_header("Content-Type", json.loads(data)["mediaType"] if data and m[2] == "manifests" else "application/octet-stream")
                self.end_headers()
                self.wfile.write(data or b"" if self.command == "GET" else b"")
            do_HEAD = do_GET
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def blob(self, data: bytes, kind: str, **more) -> dict:
        self.blobs[sha(data)] = data
        return {"mediaType": kind, "digest": sha(data), "size": len(data), **more}

    def manifest(self, repo: str, config: dict, layers: list[dict], tag: str = "") -> str:
        oci = "application/vnd.oci.image.manifest.v1+json"
        data = json.dumps({"schemaVersion": 2, "mediaType": oci, "config": config, "layers": layers}).encode()
        self.manifests[repo, sha(data)] = data
        if tag:
            self.manifests[repo, tag] = data
        return sha(data)

    def image(self, name: str, signed_by=None, says_name: str = "", says_digest: str = "") -> str:
        """Put a tiny image there, signed by a key or not; the signature can speak of another name or digest. Returns the image's full address."""
        layer = subprocess.run(["tar", "-c", "--files-from=/dev/null"], capture_output=True, check=True).stdout
        config = json.dumps({"architecture": "amd64", "os": "linux", "config": {"Labels": {"name": name}}, "rootfs": {"type": "layers", "diff_ids": [sha(layer)]}}).encode()
        digest = self.manifest(name, self.blob(config, "application/vnd.oci.image.config.v1+json"), [self.blob(layer, "application/vnd.oci.image.layer.v1.tar")], "stable")
        if signed_by:
            says = json.dumps({"critical": {"identity": {"docker-reference": says_name or f"ghcr.io/{name}"}, "image": {"docker-manifest-digest": says_digest or digest},
                                            "type": "cosign container image signature"}, "optional": None}).encode()
            proof = base64.b64encode(signed_by.sign(says, ec.ECDSA(hashes.SHA256()))).decode()
            layers = [self.blob(says, "application/vnd.dev.cosign.simplesigning.v1+json", annotations={"dev.cosignproject.cosign/signature": proof})]
            empty = json.dumps({"architecture": "", "os": "", "config": {}, "rootfs": {"type": "layers", "diff_ids": [layers[0]["digest"]]}}).encode()
            self.manifest(name, self.blob(empty, "application/vnd.oci.image.config.v1+json"), layers, digest.replace(":", "-") + ".sig")
        return f"ghcr.io/{name}@{digest}"


@pytest.fixture
def registry():
    r = Registry()
    yield r
    r.server.shutdown()


def public(key) -> bytes:
    return key.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo)


def checked_base(tmp: Path, registry: Registry, ref: str, key, key_file: bytes = b"") -> tuple[subprocess.CompletedProcess, list[str]]:
    """Run checked_base of lab/bases.sh with the real skopeo, for our own key and registry. Returns its answer and the names of the images that are in the storage afterwards."""
    here = f"127.0.0.1:{registry.server.server_port}"
    (tmp / "bin").mkdir(exist_ok=True)
    (tmp / "key.pub").write_bytes(key_file or public(key))
    (tmp / "registries.conf").write_text(f'[[registry]]\nprefix = "ghcr.io"\nlocation = "{here}"\ninsecure = true\n')
    (tmp / "storage.conf").write_text(f'[storage]\ndriver = "vfs"\ngraphroot = "{tmp}/storage"\nrunroot = "{tmp}/run"\n')
    # The real skopeo, sent to the registry on this machine. It looks up the second file of the rule under that registry's own address, so it gets a copy with the address changed.
    (tmp / "bin/skopeo").write_text(f"""#!/bin/bash
[[ "$3" == --registries.d ]] && sed 's#ghcr.io#{here}#' "$4/ublue-os.yaml" >"$4/here.yaml"
exec {shutil.which("skopeo")} --registries-conf "{tmp}/registries.conf" "$@"
""")
    (tmp / "bin/skopeo").chmod(0o755)
    env = os.environ | {"PATH": f"{tmp}/bin:{os.environ['PATH']}", "CONTAINERS_STORAGE_CONF": f"{tmp}/storage.conf", "TMPDIR": str(tmp), "HASH": sha(public(key)).removeprefix("sha256:")}
    r = subprocess.run(["bash", "-c", f'source "{BASES}"; UBLUE_KEY="{tmp}/key.pub"; UBLUE_KEY_SHA256=$HASH; checked_base "$1"', "_", ref], env=env, capture_output=True, text=True)
    images = tmp / "storage/vfs-images/images.json"
    return r, [n for i in json.loads(images.read_text()) for n in i["names"]] if images.exists() else []


skopeo = pytest.mark.skipif(os.name == "nt" or not shutil.which("skopeo") or os.geteuid() != 0, reason="needs skopeo and root (the lab container)")


@skopeo
def test_a_base_with_the_right_signature_is_taken(tmp_path, registry):
    key = ec.generate_private_key(ec.SECP256R1())
    ref = registry.image("ublue-os/bazzite", key)
    for _ in "12":                                                            # the second time the image is there already: it is checked again, and the storage stays as it is
        r, stored = checked_base(tmp_path, registry, ref, key)
        assert r.returncode == 0 and stored == [ref], r.stderr
    assert sum(p.endswith(".sig") for p in registry.asked) >= 2 and not list(tmp_path.glob("tmp.*"))                          # the folder with the rule is gone


NEVER = "no base without Universal Blue's signature"
ASKS_NOBODY = "sha256:" + "0" * 64                                            # (the registry of the test has no such image)


# What skopeo says when it refuses differs from version to version (1.13, the version line of GitHub's machines, says "Signature for identity ghcr.io/ublue-os/aurora is not
# accepted", later ones 'identity "ghcr.io/ublue-os/aurora" is not accepted'; tester of 0.1.8, F4). So only the refusal is checked: exit status 1, lab/bases.sh's own word that
# skopeo refused, and nothing in the storage. A says only for the words of lab/bases.sh itself.
@skopeo
@pytest.mark.parametrize("image, ref, key_file, says", [
    ({"signed_by": "other"}, None, b"", ""),
    ({"signed_by": None}, None, b"", ""),
    ({"signed_by": "right", "says_name": "ghcr.io/ublue-os/aurora"}, None, b"", ""),                                                         # another image of Universal Blue
    ({"signed_by": "right", "says_digest": ASKS_NOBODY}, None, b"", ""),                                                                     # a signature taken from another image
    ({"signed_by": "right", "name": "somebody/bazzite"}, None, b"", ""),
    ({"signed_by": "right"}, "ghcr.io/ublue-os/bazzite:stable", b"", "pinned by its digest"),
    ({"signed_by": "right"}, "ghcr.io/ublue-os/bazzite@sha256:0123", b"", "pinned by its digest"),
    ({"signed_by": "other"}, None, b"other", "is not the key whose hash stands in lab/bases.sh"),                                            # somebody put another key file there
])
def test_a_base_without_the_right_signature_never_gets_into_the_storage(tmp_path, registry, image, ref, key_file, says):
    keys = {"right": ec.generate_private_key(ec.SECP256R1()), "other": ec.generate_private_key(ec.SECP256R1()), None: None}
    image = {"name": "ublue-os/bazzite"} | image
    made = registry.image(image.pop("name"), keys[image.pop("signed_by")], **image)
    r, stored = checked_base(tmp_path, registry, ref or made, keys["right"], public(keys["other"]) if key_file else b"")
    assert r.returncode == 1 and says in r.stderr and stored == [], r.stderr
    assert bool(registry.asked) == (not ref and not key_file) and (NEVER in r.stderr) == (not ref)


def test_the_key_is_universal_blues():
    assert hashlib.sha256(KEY.read_bytes()).hexdigest() == re.search(r"^UBLUE_KEY_SHA256=([0-9a-f]{64})$", BASES.read_text(), re.M)[1]
    assert isinstance(load_pem_public_key(KEY.read_bytes()), ec.EllipticCurvePublicKey) and "https://github.com/ublue-os/bazzite/blob/main/cosign.pub" in BASES.read_text()


def test_the_digest_of_a_base_stands_in_one_place():
    """0.1.7 had the desktop base's digest in three files, and its version in two more. (evidence/, docs/ and data/ name the bases of older versions, as history.)"""
    hits = {f.relative_to(REPO).as_posix() for d in ("image", "lab", "packaging", "src", "tools", ".github") for f in (REPO / d).rglob("*")
            if f.is_file() and f.suffix != ".pyc" and any(ref.split("@")[1].encode() in f.read_bytes() for ref in (DESKTOP, NVIDIA))}
    assert hits == {"lab/bases.sh"}
    args = re.findall(r"^ARG (BASE_\w+|TGOS_IMAGE_VERSION)(.*)$", (REPO / "image/Containerfile").read_text(), re.M)
    assert {name for name, _ in args} == {"BASE_IMAGE", "BASE_NAME", "BASE_DIGEST", "BASE_VERSION", "BASE_REVISION", "TGOS_IMAGE_VERSION"} and not any(default for _, default in args)
    assert re.search(r'^BASE_IMAGE="\$DESKTOP_BASE"$', (REPO / "lab/image-build.sh").read_text(), re.M)


STAND_IN = r"""#!/usr/bin/env bash
echo "${0##*/} $*" >>"$ASKED"
case "${0##*/} $*" in
  skopeo*) exit "$SKOPEO" ;;
  *"{{len .RepoTags}}"*) echo 0 ;;
  *image.version*) echo 45.20261207 ;;
  *image.created*) echo 2026-12-07T04:43:55Z ;;
  *image.revision*) echo 0123 ;;
  "podman build"*) exit 3 ;;                                                  # (far enough for this test)
esac
"""


@linux
@pytest.mark.parametrize("skopeo_says, args, builds", [(0, [], DESKTOP), (0, ["--base", NVIDIA, "--variant", "nvidia-open"], NVIDIA),
                                                       (1, [], ""), (0, ["--base", "ghcr.io/ublue-os/bazzite:stable"], "")])
def test_nothing_is_built_on_a_base_that_was_not_checked(tmp_path, skopeo_says, args, builds):
    (tmp_path / "bin").mkdir()
    for name in ("podman", "skopeo"):
        (tmp_path / "bin" / name).write_text(STAND_IN)
        (tmp_path / "bin" / name).chmod(0o755)
    for part in ("lab", "image", "src/tgos", "data", "packaging"):
        shutil.copytree(REPO / part, tmp_path / "repo" / part, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.rmtree(tmp_path / "repo/packaging/look/build", ignore_errors=True)   # its packages would come from the network (tests/test_look_build.py has that step)
    env = os.environ | {"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "ASKED": str(tmp_path / "log"), "SKOPEO": str(skopeo_says), "LAB_ROOT": str(tmp_path)}
    r = subprocess.run(["bash", str(tmp_path / "repo/lab/image-build.sh"), "--evidence", str(tmp_path / "ev"), *args], env=env, capture_output=True, text=True)
    log = (tmp_path / "log").read_text() if (tmp_path / "log").exists() else ""
    assert r.returncode != 0 and ("nothing is built" in r.stderr) == (not builds), r.stderr
    if builds:
        copy, build = (re.search(rf"^{what}.*$", log, re.M) for what in ("skopeo", "podman build"))
        assert copy.start() < build.start() and copy[0].endswith(f"docker://{builds} containers-storage:{builds}") and f"--build-arg BASE_IMAGE={builds} " in build[0]
        assert "podman pull" not in log
    else:
        assert "podman build" not in log


def test_every_job_on_github_takes_the_tools_only_with_the_signature():
    """The workflow's scripts run inside the Bazzite image, as root and partly with the signing key. 0.1.7 let the machine's own podman load it without a check."""
    for name, job in JOBS.items():
        runs = [s["run"] for s in job["steps"] if "run" in s]
        assert runs[:2] == ["bash .github/scripts/make-room.sh", "bash .github/scripts/base-rule.sh"] and len(runs) > 2, name
    assert not re.search(r"\bbox\b|podman", (GITHUB / "scripts/make-room.sh").read_text())


SUDO = r"""#!/usr/bin/env bash
# stand-in: "installs" under $HERE, and its podman decides by the key in the rule that is in place then
[[ "$1" == install ]] && { mkdir -p "$HERE$(dirname "${@: -1}")"; cp "${@: -2:1}" "$HERE${@: -1}"; exit; }
[[ "$1" == podman ]] || exit 0
echo "$*" >>"$HERE/log"
key=$(sed -nE 's/.*"keyData":"([^"]*)".*/\1/p' "$HERE/etc/containers/policy.json")
if [[ "$key" == "$UBLUE" || "$PODMAN" == takes-all ]]; then exit 0; fi
[[ "$PODMAN" == offline ]] && { echo "Error: dial tcp: no route to host" >&2; exit 125; }
echo "Error: Source image rejected: cryptographic signature verification failed" >&2; exit 125
"""


@linux
@pytest.mark.skipif(not shutil.which("openssl"), reason="needs openssl")
@pytest.mark.parametrize("podman, rc, says", [("reads the rule", 0, "a foreign key is refused"), ("takes-all", 1, "the rule does not work on this machine"),
                                              ("offline", 1, "for another reason")])
def test_the_rule_on_github_is_tried_with_a_foreign_key(tmp_path, podman, rc, says):
    """A podman that does not read the rule would load any image without a word. So the rule first names a key made on the spot, and the image of the tools must be refused."""
    (tmp_path / "bin").mkdir()
    for name, text in (("sudo", SUDO), ("podman", "#!/bin/sh\necho podman version 4.9.3\n")):
        (tmp_path / "bin" / name).write_text(text)
        (tmp_path / "bin" / name).chmod(0o755)
    ublue = base64.b64encode(KEY.read_bytes()).decode()
    env = os.environ | {"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "HERE": str(tmp_path), "UBLUE": ublue, "PODMAN": podman, "TMPDIR": str(tmp_path)}
    r = subprocess.run(["bash", str(GITHUB / "scripts/base-rule.sh")], env=env, capture_output=True, text=True)
    assert r.returncode == rc and says in r.stdout + r.stderr, r.stdout + r.stderr
    tried = (tmp_path / "log").read_text().splitlines()
    assert len(tried) == 1 and tried[0].endswith(f"pull --quiet {DESKTOP}")
    policy = json.loads((tmp_path / "etc/containers/policy.json").read_text())
    assert policy["default"] == [{"type": "reject"}] and list(policy["transports"]) == ["docker"] and list(policy["transports"]["docker"]) == ["ghcr.io/ublue-os"]
    assert yaml.safe_load((tmp_path / "etc/containers/registries.d/ublue-os.yaml").read_text()) == {"docker": {"ghcr.io/ublue-os": {"use-sigstore-attachments": True}}}
    assert (policy["transports"]["docker"]["ghcr.io/ublue-os"] == [{"type": "sigstoreSigned", "keyData": ublue, "signedIdentity": {"type": "matchRepository"}}]) == (rc == 0)


# --- /dev/uhid and the other ways to make input -----------------------------------------------------------------------------------------------------------------------------
uc = module("udev_check", REPO / "image" / "build" / "udev-check.py")
OURS = "usr/lib/udev/rules.d/71-logi-ffb-uhid.rules"
TAKER = "usr/lib/udev/rules.d/72-tgos-input-access.rules"                     # TGOS's: udev-check stops the build without it (KI-83)
HORI_TAKER = "usr/lib/udev/rules.d/99-tgos-hori-keyboard.rules"               # ... and without this one, if the base opens HORI's wheel (D-231)
BASE_RULES = {"50-udev-default.rules": 'SUBSYSTEM=="input", IMPORT{builtin}="input_id"\nSUBSYSTEM=="input", GROUP="input"\nSUBSYSTEM=="input", KERNEL=="js[0-9]*", MODE="0664"\n',
              "60-steam-input.rules": 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"\n'
                                      'KERNEL=="hidraw*", ATTRS{idVendor}=="28de", MODE="0660", TAG+="uaccess"\n'}


def udev_root(root: Path, **rules) -> Path:
    """The udev rules of a base and TGOS's 72-tgos-input-access.rules, with one more file 70-new.rules (or others: file names with _ for -)."""
    for name, text in {**BASE_RULES, **{k.replace("_", "-") + ".rules": v for k, v in rules.items()}}.items():
        f = root / "usr/lib/udev/rules.d" / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    for ours in (TAKER, HORI_TAKER):
        if not (root / ours).exists():
            shutil.copy(FILES / ours, root / ours)
    return root


@linux
@pytest.mark.parametrize("rule, device", [
    ('KERNEL=="uhid", MODE="0666"', "/dev/uhid"),                                                                              # as in Bazzite 45.20261207
    ('KERNEL=="uhid", MODE="0660", TAG+="uaccess"', "/dev/uhid"),                                                              # even for the person at the screen: see the rule's file
    ('KERNEL=="uhid", RUN+="/usr/bin/setfacl -m g:games:rw $devnode"', "/dev/uhid"),
    ('KERNEL=="nothing", MODE="0666", OPTIONS+="static_node=uhid"', "/dev/uhid"),                                              # at every start, for whatever KERNEL says
    ('KERNEL=="uhid", \\\n  # for a wheel\n  MODE="0666"', "/dev/uhid"),
    ('KERNEL=="uhid", PROGRAM="/usr/bin/chmod 0666 /dev/uhid"', "/dev/uhid"),
    ('KERNEL=="uhi[^x]", ATTR{dev}=="10:239", MODE="0666"', "/dev/uhid"),
    ('KERNEL=="uhid", TAG+="xaccess-games"', "/dev/uhid"),                                                                     # for any session that asks for it (systemd 260)
    ('KERNEL=="uhid", RUN{builtin}+="uaccess"', "/dev/uhid"),                                                                  # the same as the tag, by hand
    ('KERNEL!="uhid", GOTO="end"\nMODE="0666"\nLABEL="end"', "/dev/uhid"),
    # some devices jump to a label and all others to the end, as in the files of Solaar and of this Logitech package: what stands behind the label counts
    ('SUBSYSTEM!="hidraw", GOTO="end"\nATTRS{idVendor}=="046d", GOTO="apply"\nGOTO="end"\nLABEL="apply"\nMODE="0666"\nLABEL="end"', "/dev/hidraw*"),
    ('KERNEL!="uhid", GOTO="end"\nACTION=="add", GOTO="apply"\nGOTO="end"\nLABEL="apply"\nTAG+="uaccess"\nLABEL="end"', "/dev/uhid"),
    ('GOTO="nowhere"\nKERNEL=="uhid", MODE="0666"', "/dev/uhid"),                                                              # udev ignores a GOTO without its label
    ('KERNEL=="vhci", TAG+="uaccess"', "/dev/vhci"),
    ('KERNEL=="uinput", MODE="0666"', "/dev/uinput"),
    ('SUBSYSTEM=="misc", KERNEL=="u*", MODE:="$env{RIGHTS}"', "/dev/uhid, /dev/uinput, /dev/ublk-control"),                                       # rights that cannot be read here
    ('KERNEL=="hidraw*", MODE="0666"', "/dev/hidraw*"),
    ('SUBSYSTEM=="hidraw", ATTRS{idVendor}=="046d", MODE="0664"', "/dev/hidraw*"),                                             # everybody may read
    ('SUBSYSTEM=="input", KERNEL=="event[0-9]*", MODE="0644"', "/dev/input/event*"),
    ('KERNEL=="js*", SUBSYSTEMS=="usb", MODE="0666"', "/dev/input/js*"),
    ('SUBSYSTEM=="input", MODE="0666"', "/dev/input/event*, /dev/input/js*, /dev/input/mouse*"),
    # to the person at the screen, but every device of the kind: any program of that person could read what is typed, passwords too
    ('KERNEL=="hidraw*", SUBSYSTEM=="hidraw", MODE="0660", TAG+="uaccess"', "/dev/hidraw*"),
    ('ACTION=="remove", GOTO="end"\nSUBSYSTEM=="input", KERNEL=="event*", SUBSYSTEMS=="usb", TAG+="uaccess"\nLABEL="end"', "/dev/input/event*"),
    ('SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_INPUT_KEYBOARD}=="1", TAG+="uaccess"', "/dev/input/event*"),                # all keyboards
    ('SUBSYSTEM=="hidraw", ATTRS{idVendor}!="054c", TAG+="uaccess"', "/dev/hidraw*"),                                          # all makers but one
    ('ENV{ID_INPUT_JOYSTICK}=="1", GOTO="end"\nKERNEL=="event*", TAG+="uaccess"\nLABEL="end"', "/dev/input/event*"),          # all but game controllers
    # to a group or a user: udev makes the mode 0660 when a group is given (tester of 0.1.8, F1). Who is in input or users on a PC was not shown
    ('KERNEL=="uhid", GROUP="input", MODE="0660"', "/dev/uhid"),
    ('KERNEL=="vhba_ctl", MODE="0666"', "/dev/vhba_ctl"),                                                                    # a maker of whole disks (KI-263)
    ('KERNEL=="loop-control", TAG+="uaccess"', "/dev/loop-control"),
    *((f'KERNEL=="{n}", MODE="0666"', f"/dev/{n}") for n in ("ublk-control", "zloop-control", "nvme-fabrics")),
    ('SUBSYSTEM=="vduse", KERNEL=="control", GROUP="kvm"', "/dev/vduse/control"),
    ('KERNEL=="loop[0-9]*", SUBSYSTEM=="block", TAG+="uaccess"', "/dev/loop*"),                                                # a file of the program's own behind each of them
    ('SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", MODE="0666"', "/dev/loop*"),
    ('KERNEL=="i2c-[0-99]*", TAG+="uaccess"', "/dev/i2c-*"),                                                                  # OpenRGB's rule under another file name (KI-265)
    ('SUBSYSTEM=="i2c-dev", GROUP="i2c", MODE="0660"', "/dev/i2c-*"),
    ('SUBSYSTEM=="i2c-dev", ATTR{name}=="SMBus*", TAG+="uaccess"', "/dev/i2c-*"),                                            # a kind of bus is no product
    ('KERNEL=="i2c-[0-9]*", ATTRS{name}=="SMBus*", TAG+="uaccess"', "/dev/i2c-*"),
    ('SUBSYSTEM=="block", RUN+="/usr/bin/setfacl -m g:games:rw $devnode"', "/dev/loop*"),
    ('KERNEL=="uinput", MODE="0660", GROUP="input", TAG+="uaccess"', "/dev/uinput"),
    ('KERNEL=="uinput", GROUP="wheel"', "/dev/uinput"),
    ('KERNEL=="uhid", OWNER="$env{WHO}"', "/dev/uhid"),
    # a program that root runs for the node of a real device may give it away too (chown, install ...), whatever product it is for
    ('SUBSYSTEM=="input", ATTRS{idVendor}=="046d", RUN+="/usr/bin/x"', "/dev/input/event*, /dev/input/js*, /dev/input/mouse*"),     # (no device from /dev/uinput
    ('SUBSYSTEM=="hidraw", KERNELS=="0003:046D:*", RUN+="/usr/bin/x"', "/dev/hidraw*"),                                         # has a USB parent or a hidraw node)
    ('KERNEL=="uhid", ENV{SYSTEMD_WANTS}+="x.service"', "/dev/uhid"),
    ('KERNEL=="uhid", ENV{REMOVE_CMD}="/usr/bin/x"', "/dev/uhid"),                                                            # (systemd's rule runs it when the device goes)
    # values that udev reads with C escapes (e"...") or without case (i"...", ei"...", ie"...")
    ('KERNEL==e"uh\\x69d", MODE="0666"', "/dev/uhid"),
    ('KERNEL==e"\\165input", MODE=e"0\\x3666"', "/dev/uinput"),
    ('KERNEL==ie"UH\\x49D", MODE="0666"', "/dev/uhid"),
    ('KERNEL==ei"UINPUT", MODE="0666"', "/dev/uinput"),
    ('KERNEL==i"UHID", MODE="0666"', "/dev/uhid"),
    # a property that an earlier rule sets for every input device picks nobody in particular (the real udev 255 tagged all three event nodes)
    ('SUBSYSTEM=="input", ENV{ID_FOO}="1"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"', "/dev/input/event*"),
    ('SUBSYSTEM=="input", IMPORT{cmdline}="x.y"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{x.y}=="1", TAG+="uaccess"', "/dev/input/event*"),   # the boot line
    ('SUBSYSTEM=="input", IMPORT{file}="/etc/x"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_BAR}=="1", TAG+="uaccess"', "/dev/input/event*"),
])
def test_a_rule_that_gives_input_away_stops_the_build(tmp_path, rule, device):
    """The base of 0.1.8 made /dev/uhid writable for everybody: any program could have typed and aimed as a keyboard and mouse of any name."""
    found = uc.check(udev_root(tmp_path, **{"70_new": "# x\n" + rule + "\n"}))
    gives = [f for f in found if " gives away " in f]                          # (a program that names the node is also reported as such)
    assert len(gives) == 1 and re.match(rf"usr/lib/udev/rules\.d/70-new\.rules:\d gives away {re.escape(device)}: ", gives[0]), found
    assert all(" gives away " in f or " names an input node " in f or " changes a property that 72-tgos-input-access.rules reads" in f for f in found), found


@linux
@pytest.mark.parametrize("rule, device", [
    ('ACTION=="add", SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="Some Wheel", RUN+="/usr/libexec/rebind %k"', "its event node"),
    ('KERNEL=="input*", ATTR{id/vendor}=="046d", PROGRAM="/usr/bin/x"', "the device itself"),
    ('SUBSYSTEM=="input", KERNEL=="js*", IMPORT{program}="/usr/lib/udev/x"', "its js node"),
    ('SUBSYSTEM=="input", KERNEL=="mouse*", ENV{ID_INPUT_MOUSE}=="1", ENV{SYSTEMD_WANTS}+="x.service"', "its mouse node"),
    ('SUBSYSTEM=="leds", KERNEL=="*::capslock", RUN+="/usr/bin/x"', "its lights"),
    ('SUBSYSTEM!="input", GOTO="end"\nATTRS{name}=="Some Wheel", GOTO="apply"\nGOTO="end"\nLABEL="apply"\nRUN+="/usr/bin/x"\nLABEL="end"', "the device itself"),
])
def test_a_rule_that_runs_a_program_for_a_made_up_device_stops_the_build(tmp_path, rule, device):
    """Steam's rule gives /dev/uinput to the person at the screen, so every program of that person can make an input device with any name and number."""
    found = uc.check(udev_root(tmp_path, **{"70_new": rule + "\n"}))
    made = [f for f in found if "make up" in f]                               # (the same program for a real device's node is counted of its own: see below)
    assert len(made) == 1 and re.search(rf"70-new\.rules:\d runs a program as root for what any program can make up with /dev/uinput: {device}", made[0]), found
    assert all(re.match(r"usr/lib/udev/rules\.d/70-new\.rules:\d (gives away|runs a program)", f) for f in found), found


def test_openrgbs_rule_for_the_buses_is_all_right_only_while_tgos_takes_them_back(tmp_path):
    """KI-265: without 72-tgos-mainboard-bus.rules, or with one that takes nothing away, the entry in KNOWN would be false."""
    d = tmp_path / "usr/lib/udev/rules.d"
    d.mkdir(parents=True)
    (d / "60-openrgb.rules").write_text('KERNEL=="i2c-[0-99]*", TAG+="uaccess"\n')
    bus = lambda: [line for line in uc.check(tmp_path) if "60-openrgb.rules" in line]
    assert len(bus()) == 1 and "gives away /dev/i2c-*" in bus()[0]
    ours = (REPO / "image/files/usr/lib/udev/rules.d/72-tgos-mainboard-bus.rules").read_text()
    (d / "72-tgos-mainboard-bus.rules").write_text(ours)
    assert not bus()
    (d / "72-tgos-mainboard-bus.rules").write_text(ours.replace('\nTAG-="uaccess"', '\n#TAG-="uaccess"'))
    assert bus()
    (d / "72-tgos-mainboard-bus.rules").write_text(ours)
    (tmp_path / "etc/udev/rules.d").mkdir(parents=True)
    (tmp_path / "etc/udev/rules.d/72-tgos-mainboard-bus.rules").symlink_to("/dev/null")                    # masked
    assert bus()


@linux
@pytest.mark.parametrize("rule", [
    'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"',                                     # Steam Input: as in every Bazzite
    'ACTION!="remove", KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"',
    'SUBSYSTEM=="misc", KERNEL=="uinput", TAG+="uaccess"',                                                                     # (the five of the base: wheel-package.txt)
    'KERNEL=="hidraw*", KERNELS=="*28DE:*", MODE="0660", TAG+="uaccess"',                                                     # Steam's controllers over Bluetooth: one maker
    'SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="Lic Pro Controller", TAG+="uaccess"',
    'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="046d", ATTRS{idProduct}=="c262|c266", TAG+="uaccess"',
    'SUBSYSTEM=="input", ENV{ID_INPUT_JOYSTICK}=="", GOTO="end"\nKERNEL=="event*", TAG+="uaccess"\nLABEL="end"',            # joysticks only
    'KERNEL=="kvm", GROUP="kvm", MODE="0660", OPTIONS+="static_node=kvm"',                                                     # a group for another device
    'SUBSYSTEM=="hidraw", KERNELS=="0003:046D:C2DD.*", TAG+="uaccess", MODE="0660"',
    'KERNEL=="hidraw*", ATTRS{idVendor}!="054c", GOTO="end"\nKERNEL=="hidraw*", TAG+="uaccess"\nLABEL="end"',                  # one maker's controllers
    'SUBSYSTEM!="hidraw", GOTO="end"\nATTRS{idVendor}=="046d", GOTO="apply"\nGOTO="end"\nLABEL="apply"\nTAG+="uaccess", MODE="0660"\nLABEL="end"',
    'SUBSYSTEM=="input", ENV{ID_INPUT_JOYSTICK}=="?*", TAG+="uaccess"',                                                        # systemd's own: game controllers
    'SUBSYSTEM!="input", GOTO="end"\nENV{ID_INPUT_JOYSTICK}!="?*", GOTO="end"\nTAG+="uaccess"\nLABEL="end"',
    'KERNEL=="js*", TAG+="uaccess"',                                                                                          # keyboards and mice have no such node
    'KERNEL=="uhid", GOTO="end"\nSUBSYSTEM=="misc", KERNEL=="uhid", MODE="0666"\nLABEL="end"',
    'SUBSYSTEM=="tty", KERNEL=="ttyUSB*", MODE="0666"',
    'ENV{DEVTYPE}=="usb_device", GOTO="apply"\nGOTO="end"\nLABEL="apply"\nMODE="0664"\nLABEL="end"',                           # as for printers: none of these kinds has a DEVTYPE
    'SUBSYSTEM=="leds", KERNEL=="*::RPM[1-5]", ATTRS{idVendor}=="046d", RUN+="/usr/bin/x"',                                    # a device from /dev/uinput has no USB parent
    'SUBSYSTEM=="input", RUN{builtin}+="kmod load hid-logitech-dd"',
    '# KERNEL=="uhid", MODE="0666"',
    'SUBSYSTEM=="block", ENV{ID_CDROM}=="1", TAG+="uaccess"',                                                                  # a CD drive, not every loop device
    'SUBSYSTEM=="block", RUN+="/usr/bin/mdadm --incremental $devnode"\nKERNEL=="loop[0-9]*", IMPORT{program}="/usr/bin/lvm pvscan $devnode"',      # they read the disk
    'KERNEL=="nbd*", MODE="0666"',                                                                                            # the kernel asks for CAP_SYS_ADMIN itself
    # a property that an earlier rule sets for one maker's devices, or that holds a maker's number, still names certain products
    'SUBSYSTEM=="input", ATTRS{idVendor}=="046d", ENV{ID_FOO}="1"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"',
    'SUBSYSTEM=="input", ENV{ID_VID}="$attr{id/vendor}"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_VID}=="046d", TAG+="uaccess"',
])
def test_a_harmless_rule_does_not_stop_the_build(tmp_path, rule):
    assert uc.check(udev_root(tmp_path, **{"70_new": rule + "\n"})) == []


RM = 'SUBSYSTEM=="input", ATTRS{idVendor}=="3434", ATTRS{idProduct}=="0a51", KERNEL=="js[0-9]*", RUN+="/bin/rm %E{DEVNAME}", ENV{ID_INPUT_JOYSTICK}=""'


@linux
@pytest.mark.parametrize("rules, stops", [
    (RM, False),                                                                                    # as in Bazzite 45.20261207's 51-these-are-not-joysticks-rm.rules (GitHub, 2026-12-15)
    ('SUBSYSTEM=="input", KERNEL=="js*", RUN+="/usr/bin/rm $env{DEVNAME}"', False),                 # also for a device made with /dev/uinput: its own node goes
    ('SUBSYSTEM=="input", KERNEL=="js*", RUN{program}+="/bin/rm $devnode"', False),
    ('SUBSYSTEM=="input", IMPORT{parent}="ID_*"\n' + RM, False),                                    # an import that cannot bring DEVNAME
    # anything more than removing the node itself stops the build, as every other program does
    (RM.replace("%E{DEVNAME}", "%E{DEVNAME} /etc/x"), True),
    (RM.replace("%E{DEVNAME}", "-rf %E{DEVNAME}"), True),
    (RM.replace("%E{DEVNAME}", "%E{ID_PATH}"), True),
    (RM.replace("/bin/rm", "/bin/rmdir"), True),
    (RM.replace('RUN+="/bin/rm %E{DEVNAME}"', 'PROGRAM="/bin/rm %E{DEVNAME}"'), True),
    # and so does the same rule where another rule can give DEVNAME a value: the node's name is then not the kernel's
    ('SUBSYSTEM=="input", ENV{DEVNAME}="/etc/shadow"\n' + RM, True),
    ('SUBSYSTEM=="input", IMPORT{file}="/run/x"\n' + RM, True),
    ('SUBSYSTEM=="input", IMPORT{parent}="DEV*"\n' + RM, True),
    ('SUBSYSTEM=="input", IMPORT{db}="DEVNAME"\n' + RM, True),
])
def test_a_program_that_only_removes_the_node_gives_nothing_away(tmp_path, rules, stops):
    """Removing a device's own node takes access away. The first build of 0.1.8 on GitHub stopped at hundreds of such rules of the base."""
    root = udev_root(tmp_path, **{"51_these_are_not_joysticks_rm": rules + "\n"})
    (root / "usr/lib/udev/hwdb.d").mkdir(parents=True, exist_ok=True)                            # TESTER: a base has a hardware database; without one every property counts
    (root / "usr/lib/udev/hwdb.d/60-x.hwdb").write_text("evdev:name:x:*\n KEYBOARD_KEY_1=x\n")
    found = [f for f in uc.check(root) if " changes a property that 72-tgos-input-access.rules reads" not in f]      # (an import of ID_* may bring ID_INPUT_*: RI-4)
    assert bool(found) == stops and all("51-these-are-not-joysticks-rm.rules" in f for f in found), found


@linux
@pytest.mark.parametrize("rule, stops", [
    # ATTR asks the device itself: the node of real hardware is a class device with only dev, uevent and power/ (40-usb_modeswitch.rules, GitHub, 2026-12-15)
    ('ATTR{idVendor}=="12d1", ATTR{idProduct}=="1446", RUN+="usb_modeswitch \'/%k\'"', False),
    ('ATTRS{idVendor}=="12d1", ATTRS{manufacturer}!="Android", ATTR{bInterfaceNumber}=="00", ATTR{bInterfaceClass}=="08", RUN+="usb_modeswitch \'%b/%k\'"', False),
    ('ATTRS{idVendor}=="12d1", RUN+="usb_modeswitch \'/%k\'"', True),                                # ATTRS asks the parents too
    ('ATTR{device/idVendor}=="12d1", RUN+="/usr/bin/x"', True),                                     # through the link to the parent
    ('ATTR{../idVendor}=="12d1", RUN+="/usr/bin/x"', True),
    ('ATTR{subsystem}=="input", RUN+="/usr/bin/x"', True),
    ('ATTR{dev}=="13:64", RUN+="/usr/bin/x"', True),
    ('ATTR{power/control}=="auto", MODE="0666"', True),
    # DEVNAME is the kernel's name of the node, for real hardware too (80-gpu-reset.rules, GitHub, 2026-12-15)
    ('ACTION=="change", ENV{DEVNAME}=="/dev/dri/card0", ENV{RESET}=="1", ENV{PID}!="0", RUN+="/sbin/kill -9 %E{PID}"', False),
    ('ENV{DEVNAME}=="/dev/input/event*", RUN+="/usr/bin/x"', True),
    ('ENV{DEVNAME}=="/dev/hidraw[0-9]", MODE="0666"', True),
    ('ENV{DEVNAME}!="/dev/dri/card0", RUN+="/usr/bin/x"', True),
])
def test_what_a_node_of_real_hardware_is_asked_about_itself(tmp_path, rule, stops):
    found = uc.check(udev_root(tmp_path, **{"70_new": rule + "\n"}))
    assert bool(found) == stops and all("70-new.rules" in f for f in found), found


RM_JS = 'SUBSYSTEM=="input", KERNEL=="js*", RUN+="/bin/rm %E{DEVNAME}"\n'
CAMERA = {"60-x.hwdb": "evdev:name:x:*\n KEYBOARD_KEY_1=x\n"}                                       # a hardware database that sets nothing of interest


@linux
@pytest.mark.parametrize("rules, hwdb", [
    # attribute names that udev reads through to the parent, or fills in first (second tester of 0.1.8, F1 and E4)
    ({"70-new": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{/device/id/bustype}=="0003", MODE="0666"'}, {}),
    ({"70-new": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{.//device/id/bustype}=="0003", MODE="0666"'}, {}),
    ({"70-new": 'KERNEL=="hidraw*", ATTR{//device/country}=="?*", MODE="0666"'}, {}),
    ({"70-new": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{%Pdevice/id/bustype}=="0003", MODE="0666"'}, {}),
    ({"70-new": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{%cdevice/id/bustype}=="0003", MODE="0666"'}, {}),
    ({"70-new": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{$parentdevice/id/bustype}=="0003", MODE="0666"'}, {}),
    ({"70-new": 'SUBSYSTEM=="input", KERNEL=="event*", ATTR{/device/id/bustype}=="0003", TAG+="uaccess"'}, {}),
    ({"70-new": 'KERNEL=="event*", ATTR{/device/name}=="Foo", RUN+="/usr/bin/x %s{device/name}"'}, {}),
    ({"70-new": 'SUBSYSTEM=="input", KERNEL=="input*", ATTR{/name}=="Foo*", RUN+="/usr/bin/x \'%s{name}\'"'}, {}),
    # a program for another device that opens input nodes by their path (F5)
    ({"70-new": 'ATTR{idVendor}=="046d", RUN+="/bin/sh -c \'chmod 0666 /dev/hidraw*\'"'}, {}),
    ({"70-new": 'SUBSYSTEM=="usb", ATTR{idVendor}=="046d", RUN+="/bin/sh -c \'chmod 0666 /dev/hidraw*\'"'}, {}),
    # node numbers above 255 (A11), and DEVNAME after an import that may have changed it (F3)
    ({"70-new": 'ENV{DEVNAME}=="/dev/input/event[3-9][0-9][0-9]", MODE="0666"'}, {}),
    ({"70-new": 'SUBSYSTEM=="hidraw", IMPORT{file}="/run/hid-names"\nENV{DEVNAME}=="/dev/dri/card0", MODE="0666"'}, {}),
    ({"70-new": 'SUBSYSTEM=="hidraw", IMPORT{builtin}="hwdb"\nENV{DEVNAME}=="/dev/dri/card0", MODE="0666"'}, {"70-x.hwdb": "hid:b0003g*v0000046Dp*\n DEVNAME=/dev/dri/card0\n"}),
    # ways to give DEVNAME another value before a rule removes "the node" by it (F2)
    ({"10-a": 'SUBSYSTEM=="input", KERNEL=="js*", IMPORT{builtin}="hwdb \'tgos:x\'"', "51-these-are-not-joysticks-rm": RM_JS}, {"10-x.hwdb": "tgos:*\n DEVNAME=/dev/input/js0 /etc/x\n"}),
    ({"10-a": 'SUBSYSTEM=="input", IMPORT{cmdline}="DEVNAME"', "51-these-are-not-joysticks-rm": RM_JS}, CAMERA),
    ({"10-a": 'SUBSYSTEM=="input", IMPORT{parent}="DEV%cNAME"', "51-these-are-not-joysticks-rm": RM_JS}, CAMERA),
    ({"10-a": 'SUBSYSTEM=="input", ENV{WHICH}="DEVNAME"\nSUBSYSTEM=="input", IMPORT{parent}="$env{WHICH}"', "51-these-are-not-joysticks-rm": RM_JS}, CAMERA),
])
def test_what_the_second_prover_found_stops_the_build(tmp_path, rules, hwdb):
    """The second tester of 0.1.8 (2026-12-15) built these against the relaxations made after the first builds on GitHub; the real udev 255 acted on its forms (UNIT)."""
    root = udev_root(tmp_path, **{k: v.rstrip("\n") + "\n" for k, v in rules.items()})
    for name, text in hwdb.items():
        (root / "usr/lib/udev/hwdb.d").mkdir(parents=True, exist_ok=True)
        (root / "usr/lib/udev/hwdb.d" / name).write_text(text)
    assert uc.check(root), rules


@linux
def test_the_shapes_of_the_real_base_still_pass_with_a_hardware_database(tmp_path):
    root = udev_root(tmp_path, **{"40_usb_modeswitch": 'ATTR{idVendor}=="12d1", ATTR{idProduct}=="1446", RUN+="usb_modeswitch \'/%k\'"\n',
                                  "51_these_are_not_joysticks_rm": RM + "\n", "70_new": 'SUBSYSTEM=="input", KERNEL=="js*", RUN+="/bin/rm $devnode"\n'})
    (root / "usr/lib/udev/hwdb.d").mkdir(parents=True)
    (root / "usr/lib/udev/hwdb.d/60-x.hwdb").write_text(CAMERA["60-x.hwdb"])
    assert uc.check(root) == []
    (root / "usr/lib/udev/rules.d/10-a.rules").write_text('SUBSYSTEM=="input", IMPORT{file}="/run/x"\n')      # DEVNAME may change: only $devnode still passes
    found = [f for f in uc.check(root) if " changes a property that 72-tgos-input-access.rules reads" not in f]      # (the import may bring ID_INPUT_* too: RI-4)
    assert [f.partition(" ")[0] for f in found] == ["usr/lib/udev/rules.d/51-these-are-not-joysticks-rm.rules:1"], found


@linux
@pytest.mark.parametrize("lines, stops", [
    ("".join(f"c /dev/lp{n} 0660 root lp - 6:{n}\n" for n in range(4)), False),                     # as in the base (GitHub, 2026-12-15): the parallel port's printers
    ("# printers\nc  /dev/lp0  0660 root lp - 6:0\n", False),                                       # (spaces as the file has them do not matter)
    ("c /dev/lp4 0660 root lp - 6:4\n", True),                                                      # only the lines that were read
    ("c /dev/lp0 0666 root lp - 6:0\n", True),
    ("c /dev/lp0 0660 root lp - 10:239\n", True),                                                   # /dev/uhid's number under a printer's name
])
def test_only_the_printer_nodes_that_were_read_pass(tmp_path, lines, stops):
    root = udev_root(tmp_path)
    (root / "usr/lib/tmpfiles.d").mkdir(parents=True)
    (root / "usr/lib/tmpfiles.d/cups-lp.conf").write_text(lines)
    assert bool(uc.check(root)) == stops, uc.check(root)
    assert len(uc.KNOWN_LINES) == 9 and all(reason for reason in uc.KNOWN_LINES.values())


@linux
def test_a_rule_that_the_check_cannot_read_stops_the_build(tmp_path):
    """A later udev may know more ways to write a rule. What the check does not understand must not pass without a word."""
    found = uc.check(udev_root(tmp_path, **{"70_new": 'KERNEL=="tty*", MODE=x"0666"\n'}))
    assert len(found) == 1 and "70-new.rules:1 has a part that this check cannot read: KERNEL" in found[0], found


@linux
def test_etc_and_tmpfiles_count_as_on_a_pc(tmp_path):
    """A file in /etc, or a link to /dev/null there, hides the one of the same name in /usr/lib. tmpfiles.d can change the rights of a device too."""
    root = udev_root(tmp_path, **{"70_new": 'KERNEL=="uhid", MODE="0666"\n'})
    etc = root / "etc/udev/rules.d"
    etc.mkdir(parents=True)
    (etc / "70-new.rules").symlink_to("/dev/null")
    assert uc.check(root) == []
    (etc / "70-new.rules").unlink()
    (etc / "70-new.rules").write_text('KERNEL=="uinput", MODE="0666"\n')
    assert [f.split(":")[0] for f in uc.check(root)] == ["etc/udev/rules.d/70-new.rules"]
    (etc / "70-new.rules").write_text("")
    tmpfiles = root / "usr/lib/tmpfiles.d"
    tmpfiles.mkdir(parents=True)
    (tmpfiles / "a.conf").write_text("c! /dev/uinput 0600 - - - 10:223\nz /dev/uhid 0666 - - -\na+ /dev/input/event* - - - - u:1000:r\nd /dev/shm/x 0777 - - -\n")
    assert [f.partition(": ")[0] for f in uc.check(root)] == ["usr/lib/tmpfiles.d/a.conf:2 gives away /dev/uhid", "usr/lib/tmpfiles.d/a.conf:3 gives away /dev/input/event*"]


# The lines with which the tester of 0.1.8 tried udev-check.py, as "id|kind|line" (kind: udev, udevd, tmpfiles). The tester ran each with the real udevadm, systemd-udevd or
# systemd-tmpfiles of systemd 255 too (evidence/fixes/real-pc/base/prover/logs/cases-summary.txt): 30 of them opened /dev/uhid, /dev/uinput or input nodes that the check passed.
PROVER_CASES = {line.split("|")[0]: line.split("|", 2)[1:] for f in ("cases.txt", "more.txt", "more2.txt")
                for line in (REPO / "evidence/fixes/real-pc/base/prover/cases" / f).read_text().splitlines() if line and not line.startswith("#")}


@linux
@pytest.mark.parametrize("case", sorted(PROVER_CASES))
def test_every_line_of_the_prover_stops_the_build(tmp_path, case):
    """Classes ([[:digit:]]), owner and group, every program, static nodes with "./" or "..", and tmpfiles paths with "//", "/./", braces, a folder above the node, a user or a
    group. (T7, /dev/input/../uhid, systemd-tmpfiles 255 refused, and C7 and A6 changed nothing in the tester's run: they count anyway.)"""
    kind, line = PROVER_CASES[case]
    if kind == "tmpfiles":
        root = udev_root(tmp_path)
        (root / "usr/lib/tmpfiles.d").mkdir(parents=True)
        (root / "usr/lib/tmpfiles.d/90-case.conf").write_text(line + "\n")
    else:
        root = udev_root(tmp_path, **{"90_case": line.replace("\\n", "\n") + "\n"})
    found = uc.check(root)
    assert found and all(re.match(r"usr/lib/(udev/rules|tmpfiles)\.d/90-case\.(rules|conf):\d ", f) for f in found), found


def record_of_the_base(root: Path) -> Path:
    """The udev rules of the base of 0.1.8 that the record shows: the files of logitech-trueforce (wheel-package.txt), the five lines for /dev/uinput, and the rules in KNOWN, which
    quote the base. TGOS's file stands in the place of 71-logi-ffb-uhid.rules."""
    record = (REPO / "evidence/fixes/real-pc/base/wheel-package.txt").read_text().split("=================== the base of 0.1.7")[0]
    rules = root / "usr/lib/udev/rules.d"
    rules.mkdir(parents=True)
    for ours in (TAKER, HORI_TAKER, "usr/lib/udev/rules.d/72-tgos-mainboard-bus.rules", "usr/lib/udev/rules.d/72-tgos-vm-devices.rules"):    # (TGOS's own, which the base does not have)
        shutil.copy(FILES / ours, root / ours)
    for name, body in re.findall(r"^--- /usr/lib/udev/rules\.d/(\S+)\n(.*?)(?=^--- |^## )", record, re.M | re.S):
        (rules / name).write_text(body)
    for name, line in re.findall(r"^/usr/lib/udev/rules\.d/(\S+?):\d+:(.*uinput.*)$", record, re.M):
        with (rules / name).open("a") as f:
            f.write(line + "\n")
    for name, text in uc.KNOWN:
        if text not in [r[2] for r in uc.rules(root) if r[0].name == name]:
            with (rules / name).open("a") as f:
                f.write(text + "\n")
    return root


@linux
def test_what_the_record_shows_of_the_base_still_passes(tmp_path):
    """Owner, group and every program count now. The rules of the base that the record shows still pass with TGOS's file, and the base's own file still stops the build at its
    one line. (systemd 262.2's own rules were tried with evidence/fixes/real-pc/base/fixes/udev-check-base-like.txt; the whole base can only be tried by a real build.)"""
    root = record_of_the_base(tmp_path)
    assert {f.name for f in (root / "usr/lib/udev/rules.d").iterdir()} >= {"70-logitech-trueforce.rules", "72-logitech-g923-rebind.rules", "60-steam-input.rules", "99-systemd.rules"}
    assert [f.partition(": ")[0] for f in uc.check(root)] == ["usr/lib/udev/rules.d/71-logi-ffb-uhid.rules:6 gives away /dev/uhid"]       # the base's file
    shutil.copy(FILES / OURS, root / OURS)
    assert uc.check(root) == []


@linux
def test_only_a_mask_hides_a_rule_file(tmp_path):
    """systemd 262 passes over an entry in /etc that is neither a mask (a link to /dev/null, an empty file) nor a regular file, and reads the file of the same name in /usr/lib."""
    root = udev_root(tmp_path, **{"70_new": 'KERNEL=="uhid", MODE="0666"\n'})
    etc = root / "etc/udev/rules.d"
    etc.mkdir(parents=True)
    for make, hidden in ((lambda e: e.symlink_to("/nowhere/70-new.rules"), False), (lambda e: e.mkdir(), False), (lambda e: e.symlink_to("/dev/null"), True),
                         (lambda e: e.write_text(""), True)):
        entry = etc / "70-new.rules"
        make(entry)
        assert (uc.check(root) == []) == hidden, entry
        entry.rmdir() if entry.is_dir() and not entry.is_symlink() else entry.unlink()


@linux
def test_tmpfiles_lines_for_other_devices_and_folders_pass(tmp_path):
    """systemd 262.2's own lines for /dev (static-nodes-permissions.conf), TGOS's dashboard, and a node made with root's rights."""
    root = udev_root(tmp_path)
    (root / "usr/lib/tmpfiles.d").mkdir(parents=True)
    shutil.copy(FILES / "usr/lib/tmpfiles.d/zz-tgos-vm-devices.conf", root / "usr/lib/tmpfiles.d")          # takes back what the line for vhost-net gives (D-260)
    (root / "usr/lib/tmpfiles.d/static-nodes-permissions.conf").write_text("""# comment: z /dev/uhid 0666 - - -
z /dev/snd/seq      0660 - audio -
z /dev/loop-control 0660 - disk  -
z /dev/net/tun      0666 - -     -
z /dev/kvm          0666 - kvm -
z /dev/vhost-net    0666 - kvm -
c! /dev/uinput 0600 - - - 10:223
c! /dev/uhid 0600 root root - 10:239
d /run/tgos 0755 root root -
d /var/lib/tgos/attestation 0755 root root -
Z /dev/snd 0660 - audio -
z /dev/input 0755 - - -
L /dev/uhid-link - - - - /dev/null
""")
    assert uc.check(root) == []
    (root / "usr/lib/tmpfiles.d/a.conf").write_text("A /dev/input - - - - group:games:rw\nt /dev/uhid - - - - security.SMACK64=_\nz /dev/uhid :0606 - - -\n")
    assert [f.partition(": ")[0] for f in uc.check(root)] == [
        "usr/lib/tmpfiles.d/a.conf:1 gives away /dev/input/event*, /dev/input/js*, /dev/input/mouse*", "usr/lib/tmpfiles.d/a.conf:2 gives away /dev/uhid",
        "usr/lib/tmpfiles.d/a.conf:3 gives away /dev/uhid"]


@linux
@pytest.mark.parametrize("line, says", [
    ("c /dev/myuhid 0666 - - - 10:239", "makes a device node that others may open"),                                          # /dev/uhid under another name
    ("c /run/x/uinput 0660 - users - 10:223", "makes a device node that others may open"),
    ("c /run/myuhid - - - - 10:239", "makes a device node that others may open"),                                             # without a mode: 0644
    ("b+ /run/disk - - - - 8:0", "makes a device node that others may open"),
    ("C /run/u 0666 - - - /dev/uhid", "copies a device node, which keeps its number"),
    ("C /run/inp - - - - /dev/input\nz /run/inp/event50 0666 - - -", "copies a device node, which keeps its number"),            # the copy is opened by a later line
    ("C /run/all - - - - /", "copies a device node, which keeps its number"),
    ("c! /dev/uhid 0600 - - - 10:239", None),                                                                                   # as kmod's static nodes: root's only
    ("c /run/x 0600 root root - 10:239", None),
    ("C /etc/x - - - - /usr/share/factory/etc/x", None),
    ("C /etc/x - - - -", None),
])
def test_a_tmpfiles_line_that_makes_or_copies_a_device_node_stops_the_build(tmp_path, line, says):
    """A node is opened by its number, not by its name: systemd-tmpfiles 255 made /dev/myuhid 0666 with the number of /dev/uhid, and copied /dev/uhid with its number."""
    root = udev_root(tmp_path)
    (root / "usr/lib/tmpfiles.d").mkdir(parents=True)
    (root / "usr/lib/tmpfiles.d/a.conf").write_text(line + "\n")
    first = line.split("\n")[0]
    assert uc.check(root) == ([f"usr/lib/tmpfiles.d/a.conf:1 {says}: {first}"] if says else []), uc.check(root)


@linux
@linux
@pytest.mark.parametrize("hwdb, stops", [
    ("evdev:input:b*\n ID_FOO=1\n", True),                                                                                    # every input device
    ("# all of them\nevdev:name:*:*\n# (a comment inside an entry is skipped)\n ID_FOO=1\n", True),
    ("evdev:input:b0003v1A2Bp*\nevdev:input:b*\n ID_FOO=1\n", True),                                                          # one match for one maker, one for all
    ("evdev:input:b0003v046Dp*\n ID_FOO=1\n", False),                                                                         # one maker's devices
])
def test_a_property_that_the_hardware_database_gives_to_every_device_picks_nobody(tmp_path, hwdb, stops):
    root = udev_root(tmp_path, **{"70_new": 'SUBSYSTEM=="input", IMPORT{builtin}="hwdb"\nSUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"\n'})
    (root / "usr/lib/udev/hwdb.d").mkdir(parents=True)
    (root / "usr/lib/udev/hwdb.d/70-x.hwdb").write_text(hwdb)
    found = uc.check(root)
    assert found == (['usr/lib/udev/rules.d/70-new.rules:2 gives away /dev/input/event*: SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_FOO}=="1", TAG+="uaccess"'] if stops else []), found


def test_a_hardware_database_that_sets_a_command_stops_the_build(tmp_path):
    """systemd's own rule runs REMOVE_CMD when a device goes away (KNOWN), so a hardware database that sets it stops the build."""
    root = udev_root(tmp_path)
    (root / "usr/lib/udev/hwdb.d").mkdir(parents=True)
    (root / "usr/lib/udev/hwdb.d/70-x.hwdb").write_text("evdev:name:*:*\n ID_INPUT_KEY=1\n")
    assert uc.check(root) == []
    (root / "usr/lib/udev/hwdb.d/70-x.hwdb").write_text("evdev:name:*:*\n REMOVE_CMD=/usr/bin/x\n")
    assert uc.check(root) == ["usr/lib/udev/hwdb.d:0 the hardware database sets a property with which root runs a program: REMOVE_CMD"]


@linux
def test_every_rule_that_was_read_is_named_as_it_stands_there(tmp_path):
    """KNOWN holds the whole text of a rule. If a later base changes it, somebody has to read it again."""
    assert len(uc.KNOWN) == 54 and {f for f, _ in uc.KNOWN} == {
        "50-udev-default.rules", "99-fanatec-wheel-perms.rules", "99-hori-wheel.rules", "60-steam-input.rules", "71-powera-gdu.rules", "71-seat.rules", "80-iio-sensor-proxy.rules",
        "80-libinput-device-groups.rules", "90-libinput-fuzz-override.rules", "99-input-remapper.rules", "70-logitech-trueforce.rules", "60-fido-id.rules", "99-systemd.rules",
        # read on 2026-12-15, from the first builds on GitHub
        "11-dm-lvm.rules", "95-dm-notify.rules", "70-uaccess.rules", "80-stelladaptor-joystick.rules", "90-dolphin-motion.rules", "99-fanatec.rules", "99-razer.rules",
        "80-gpu-reset.rules",
        "60-openrgb.rules", "60-ddcutil-i2c.rules",                                                     # 2026-12-22: the I2C buses (KI-265)
        "69-vhba.rules",                                                                                # 2026-12-22: its driver is closed (KI-263)
        "72-tgos-vm-devices.rules",                                                                     # TGOS's own (KI-214)
        "72-tgos-ai-processor.rules",                                                                   # TGOS's own (KI-319)
        "60-input-tgos-pedals.rules",                                                                         # TGOS's own (KI-571)
        "72-tgos-input-access.rules"}                                                                   # TGOS's own (KI-83)
    assert all(reason for reason in uc.KNOWN.values())
    for n, (name, text) in enumerate(uc.KNOWN):
        for change, expect in ((text, 0), (text + ', ENV{X}="1"', 1)):
            first = 'SUBSYSTEM=="input", IMPORT{builtin}="input_id"\nIMPORT{builtin}="hwdb"\n'
            if name == "80-gpu-reset.rules":                                                            # its DEVNAME counts only where an import may have set it
                first += 'IMPORT{file}="/run/x"\n'
            root = udev_root(tmp_path / f"{n}-{expect}", **{"00_first": first})
            (root / "usr/lib/udev/rules.d" / name).write_text(change + "\n")
            if (name, text) in uc.TAKEN_BACK:
                shutil.copy(FILES / "usr/lib/udev/rules.d" / uc.TAKEN_BACK[name, text][0], root / "usr/lib/udev/rules.d")
            (root / "usr/lib/udev/hwdb.d").mkdir(parents=True, exist_ok=True)                          # as libgphoto2's: cameras by their interface class too
            (root / "usr/lib/udev/hwdb.d/20-camera.hwdb").write_text("usb:v*p*d*dc*dsc*dp*ic06isc01ip01*\n ID_GPHOTO2=1\n")
            found = [f for f in uc.check(root) if " changes a property that 72-tgos-input-access.rules reads" not in f
                     or name == "60-input-tgos-pedals.rules" and name in f]                                    # (00-first's import: RI-4; the pedals' rule does nothing else)
            assert bool(found) == bool(expect) and len(uc.found(root)) >= 1, (name, change)


def test_the_file_of_the_base_is_replaced_and_keeps_its_other_rule():
    text = (FILES / OURS).read_text()
    assert [line for line in text.splitlines() if line and line[0] != "#"] == ['KERNEL=="hidraw*", SUBSYSTEM=="hidraw", KERNELS=="0003:046D:C2DD.*", TAG+="uaccess", MODE="0660"']
    build = (REPO / "image/build/build.sh").read_text()
    # both checks see the whole image: after TGOS's files and after the packaging hooks, which install a tmpfiles.d file and units (tester of 0.1.8, F3)
    assert build.index('install -m "$mode" "$CTX/image/files/$f"') < build.index('for inst in "$CTX"/packaging/*/install.sh; do') < build.index("\ndone\n", build.index(
        'for inst in "$CTX"/packaging/*/install.sh; do')) < build.index('python3 "$CTX/image/build/rollback-check.py"\n') < build.index(
        'python3 "$CTX/image/build/udev-check.py"\n') < build.index("# --- 8. self-checks")
    assert build.count("image/build/rollback-check.py") == build.count("image/build/udev-check.py") == 1


# --- the protected kernel parameters ----------------------------------------------------------------------------------------------------------------------------------------
rc = module("rollback_check_words", REPO / "image" / "build" / "rollback-check.py")
JUST = "usr/share/ublue-os/just/"
# Bazzite 45.20261207, 96-bazzite-anticheat.just: what matters of it here
ANTICHEAT_JUST = """# Check this system against Easy Anti-Cheat's Linux v2 requirements
[group("gaming")]
[positional-arguments]
check-anticheat *ARGS:
    #!/usr/bin/pkexec /usr/bin/bash
    KARGS=(lockdown=integrity iommu.passthrough=0 intel_iommu=on sysctl.kernel.kexec_load_disabled=1)
    if [[ "$1" == --unset-kargs ]]; then
        REMOVE=()
        for karg in "${KARGS[@]}"; do
            REMOVE+=("--delete-if-present=${karg}")
        done
        rpm-ostree kargs "${REMOVE[@]}"
    fi
"""


def words_root(tmp_path: Path, file: str = "", text: str = "") -> Path:
    root = bazzite_root(tmp_path)
    (root / JUST / "96-bazzite-anticheat.just").write_text(ANTICHEAT_JUST)
    if file:
        (root / file).parent.mkdir(parents=True, exist_ok=True)
        (root / file).write_text(text)
    return root


@linux
@pytest.mark.parametrize("file, text, says", [
    (JUST + "80-new.just", "no-lockdown:\n    rpm-ostree kargs --delete=lockdown=integrity\n",
     JUST + "80-new.just (recipe no-lockdown) may take a protected kernel parameter away (`--delete=lockdown"),
    (JUST + "80-new.just", "x:\n    #!/usr/bin/bash\n    for k in a b; do\n        rpm-ostree kargs \\\n            --delete-if-present=${k}\n    done\n", "`--delete-if-present=${k}`"),
    ("usr/bin/fix", '#!/bin/bash\nrpm-ostree kargs --delete-if-present="iommu.strict=1"\n', "usr/bin/fix may take"),
    ("usr/bin/fix", "#!/bin/bash\nrpm-ostree kargs --delete lockdown\n", "`--delete lockdown`"),                                              # without a value it takes any
    ("usr/bin/fix", "#!/bin/bash\nrpm-ostree kargs --replace=lockdown=integrity=confidentiality\n", "`--replace=lockdown"),
    ("usr/bin/fix", "#!/bin/bash\nrpm-ostree kargs --append-if-missing=amd_iommu=off\n", "`--append-if-missing=amd_iommu=off`"),             # the last one counts
    ("usr/bin/fix", "#!/bin/bash\nrpm-ostree kargs --delete=lsm=lockdown,yama\n", "`--delete=lsm"),                                         # its value comes from the kernel
    ("usr/lib/kernel/install.d/60-x.install", '#!/bin/bash\ngrubby --update-kernel=ALL --remove-args="quiet lockdown=integrity"\n', "`--remove-args="),
    ("usr/libexec/tool", '#!/usr/bin/python3\nimport subprocess\nsubprocess.run(["rpm-ostree", "kargs", "--delete", word])\n', "usr/libexec/tool may take"),
    ("usr/lib/ujust/lib.sh", "ostree admin instutil set-kargs root=UUID=1 rw\n", "`instutil set-kargs`"),                                   # writes the whole list anew
    ("usr/lib/python3.15/site-packages/tuned/new.py", 'cmd = "grubby --remove-args=%s" % words\n', "site-packages/tuned/new.py may take"),
    ("usr/lib/tuned/profiles/fast/tuned.conf", "[main]\ninclude=balanced\n\n[bootloader]\ncmdline=+skew_tick=1 iommu.strict=0\n", "`cmdline=+skew_tick=1 iommu.strict=0`"),
    ("etc/tuned/profiles/fast/tuned.conf", '[bootloader]\ncmdline_fast = "lockdown=none"\n', "etc/tuned/profiles/fast/tuned.conf may take"),
    ("usr/libexec/tool", "#!/bin/bash\nsed -i 's/ lockdown=[a-z]*//' /boot/loader.1/entries/*.conf\n", "`loader.1/entries`"),                           # the boot entry itself
])
def test_a_base_that_takes_protected_parameters_away_stops_the_build(tmp_path, file, text, says):
    """The base of 0.1.8 brought `ujust check-anticheat --unset-kargs`: one question, and the next start is no Protected Gaming Mode any more."""
    found = rc.check(words_root(tmp_path, file, text))
    assert len(found) == 1 and says in found[0] and "KNOWN_WORDS" in found[0], found


# The forms that the tester of 0.1.8 found rollback-check.py missing (evidence/fixes/real-pc/base/prover/ptests/test_prover_rollback.py, F2), and two more of the kind
UNSET = "rpm-ostree kargs --delete=lockdown=integrity\n"


@linux
@pytest.mark.parametrize("files, says", [
    ({JUST + "80-x.just": "no-lockdown:\n    bash /usr/share/bazzite/unset.sh\n", "usr/share/bazzite/unset.sh": UNSET}, "usr/share/bazzite/unset.sh may take"),    # (bash needs no #!)
    ({"usr/bin/fix": "#!/bin/bash\nOP=delete\nrpm-ostree kargs --$OP=lockdown=integrity\n"}, "usr/bin/fix may take a protected kernel parameter away (`--$`)"),
    ({JUST + "80-y.just": 'import "/usr/share/bazzite/extra.just"\n', "usr/share/bazzite/extra.just": "no-lockdown:\n    " + UNSET},
     "usr/share/bazzite/extra.just (recipe no-lockdown) may take"),
    ({JUST + "80-y.just": "import? 'more/extra'\n", JUST + "more/extra": "no-lockdown:\n    " + UNSET}, JUST + "more/extra (recipe no-lockdown) may take"),
    ({"etc/systemd/system/unlock.service": "[Service]\nType=oneshot\nExecStart=/usr/bin/" + UNSET}, "etc/systemd/system/unlock.service may take"),
    ({"usr/lib/systemd/user/unlock.service": "[Service]\nExecStart=/usr/bin/pkexec /usr/bin/" + UNSET}, "usr/lib/systemd/user/unlock.service may take"),
    ({"usr/lib/python3.14/site-packages/hhd/kargs.py": f'import subprocess\nsubprocess.run("{UNSET.strip()}", shell=True)\n'}, "site-packages/hhd/kargs.py may take"),
    ({"etc/xdg/autostart/x.desktop": f"[Desktop Entry]\nExec=sh -c '{UNSET.strip()}'\n"}, "etc/xdg/autostart/x.desktop may take"),
    ({"usr/bin/fix": "#!/bin/bash\n/usr/share/bazzite/switch\n", "usr/share/bazzite/switch": "#!/bin/sh\nrpm-ostree rebase ostree-image-signed:docker://ghcr.io/ublue-os/bazzite\n"},
     "usr/share/bazzite/switch runs `rpm-ostree rebase`"),
])
def test_other_places_that_take_protected_parameters_away_stop_the_build(tmp_path, files, says):
    root = words_root(tmp_path)
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    found = rc.check(root)
    assert len(found) == 1 and says in found[0], found


@linux
def test_only_what_runs_is_followed(tmp_path):
    """A file that a recipe only shows is no program, and a script that does nothing of the kind passes."""
    root = words_root(tmp_path, JUST + "80-x.just", "show:\n    cat /usr/share/bazzite/notes.txt\n    bash /usr/share/bazzite/fine.sh\n    /usr/share/bazzite/missing.sh\n")
    (root / "usr/share/bazzite").mkdir(parents=True)
    (root / "usr/share/bazzite/notes.txt").write_text("To leave the protected mode: " + UNSET)
    (root / "usr/share/bazzite/fine.sh").write_text("#!/bin/bash\nrpm-ostree kargs | grep -q lockdown=integrity\n")
    assert rc.check(root) == []


@linux
@pytest.mark.parametrize("file, text", [
    ("usr/bin/fix", "rpm-ostree kargs --delete-if-present=amd_iommu=off --delete-if-present=nomodeset"),                                     # bazzite-hardware-setup: good for TGOS
    ("usr/bin/fix", "rpm-ostree kargs --append-if-missing=intel_iommu=on --append-if-missing=video=$mode"),
    ("usr/bin/fix", "rpm-ostree kargs --delete-if-present=nowatchdog"),
    ("usr/bin/fix", 'mokutil --delete "$key"'),
    ("usr/bin/fix", "rpm-ostree kargs | grep -q lockdown=integrity"),
    ("usr/bin/fix", 'for f in /boot/loader/entries/*.conf; do grep -H ^title "$f"; done'),
    ("usr/lib/tuned/profiles/network-latency/tuned.conf", "[bootloader]\ncmdline_network_latency=skew_tick=1 tsc=reliable"),
    ("usr/lib/tuned/profiles/x/tuned.conf", "[bootloader]\ncmdline_x=+lockdown=integrity\ncmdline_y=-lockdown=integrity"),                   # "-" takes back another profile's word
    ("usr/lib/tuned/profiles/aws/tuned.conf", "[bootloader.thunderx]\ntype=bootloader\nuname_regex=aarch64\ncmdline=+iommu.strict=0"),      # read: KNOWN_WORDS
])
def test_other_changes_of_the_boot_entry_do_not_stop_it(tmp_path, file, text):
    assert rc.check(words_root(tmp_path, file, f"#!/bin/bash\n{text}\n")) == []


@linux
def test_bazzites_recipe_counts_as_read_only_while_tgos_recipe_runs_in_its_place(tmp_path):
    root = words_root(tmp_path)
    assert rc.check(root) == [] and set(rc.KNOWN_WORDS) == {
        (JUST + "96-bazzite-anticheat.just", "check-anticheat"), ("usr/lib/python3*/site-packages/tuned/plugins/plugin_bootloader.py", ""), ("usr/lib/tuned/profiles/aws/tuned.conf", ""),
        ("usr/libexec/tgos/tgos-update-kargs", "")}
    ours = root / JUST / "60-custom.just"
    ours.write_text(ours.read_text().replace('\ncheck-anticheat ACTION="":\n', '\ncheck-eac ACTION="":\n'))
    assert [f.split(" may ")[0] for f in rc.check(root)] == [JUST + "96-bazzite-anticheat.just (recipe check-anticheat)"]
    build = (REPO / "image/build/build.sh").read_text()
    assert '[[ "$(ujust --show check-anticheat)" == *"ujust tgos-mode general"* ]] ||' in build and "96-bazzite-anticheat.just --show check-anticheat" in build      # the real just


@linux
@pytest.mark.parametrize("action, rc_, says", [("", 0, ["BAZZITE"]), ("--unset-kargs", 1, ["Nothing changed", "ujust tgos-mode general", "ujust tgos-mode protected"]),
                                               ("--set-kargs", 1, ["Nothing changed", "ujust tgos-restore-parameters"]), ("--other", 2, ["usage: ujust check-anticheat"])])
def test_check_anticheat_looks_and_never_changes_the_boot_entry(tmp_path, action, rc_, says):
    """Without an option Bazzite's check runs, and only with that name: no option reaches it. With one, TGOS's way is explained."""
    body = (FILES / JUST / "60-custom.just").read_text().split('\ncheck-anticheat ACTION="":\n', 1)[1].split("\n\n", 1)[0]
    assert body.count("{{") == 1 and body.count("/usr/bin/just ") == 1
    script = "\n".join(line.removeprefix("    ") for line in body.splitlines()).replace("{{ ACTION }}", action).replace("/usr/bin/just ", f"'{tmp_path}/just' ")
    (tmp_path / "just").write_text(f'#!/bin/sh\necho BAZZITE\necho "$SHELL $*" >>"{tmp_path}/log"\n')
    (tmp_path / "just").chmod(0o755)
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, env=os.environ | {"SHELL": "/home/linuxbrew/.linuxbrew/bin/zsh"})
    assert r.returncode == rc_ and all(t in r.stdout for t in says), r.stdout + r.stderr
    log = (tmp_path / "log").read_text() if (tmp_path / "log").exists() else ""
    assert log == ("/usr/bin/bash --justfile /usr/share/ublue-os/just/96-bazzite-anticheat.just check-anticheat\n" if not action else "")       # (pkexec refuses Homebrew's shell)


@linux
@pytest.mark.parametrize("words, says", [
    ("quiet rhgb", ""), ("preempt=full splash", ""),
    ("mitigations=off", "mitigations=off: disables CPU side-channel mitigations"), ("quiet iommu=pt", "iommu=pt: not an IOMMU parameter of TGOS"),
    ("lockdown=none", "lockdown=none: TGOS sets this parameter"), ("sysctl.kernel.yama.ptrace-scope=0", "TGOS sets this parameter"),
    ("systemd.unit=rescue.target", "selects the boot target"), ("init=/usr/bin/bash", "replaces the init process"), ('dyndbg=\\"file x\\"', "not clean"),
])
def test_kernel_parameters_of_the_base_must_not_spoil_the_protected_mode(tmp_path, words, says):
    """bootc puts the words of every file in kargs.d on the boot entry of every PC with the next update. Bazzite 45.20261207 brought the first file of its own (quiet rhgb)."""
    (tmp_path / "10-bazzite-plymouth.toml").write_text(f'# from the base\nkargs = ["{words}"]\n')
    (tmp_path / "20-arm.toml").write_text('kargs = ["iommu=pt"]\nmatch-architectures = ["aarch64"]\n')
    proc, out = _gen_kargs(tmp_path, OGC_CONFIG)
    assert (proc.returncode == 0) == (not says) == out.exists() and says in proc.stderr, proc.stderr
    if not says:
        assert json.loads((tmp_path / "report.json").read_text())["kargs_of_the_base"] == words.split()
