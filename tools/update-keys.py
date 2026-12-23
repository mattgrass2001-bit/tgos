#!/usr/bin/env python3
"""The private keys that sign TGOS's updates: make them, check them, sign a version. ONLY BY HAND, by the maintainer (CONTRIBUTING.md, rule 6). The guide is docs/update-keys.md.

  python3 -I tools/update-keys.py make            once: two USB sticks with new keys and a copy of the present ones, and the key for developer builds. Nothing is deleted
  python3 -I STICK/update-keys.py sign VERSION DIGEST DIGEST
                                                  for each release: sign the images that GitHub has built, a few minutes. It writes VERSION.json, which holds nothing secret. The two
                                                  digests come from the record of the release test, not from GitHub: whoever has stolen a GitHub login could change them there
  python3 -I STICK/update-keys.py check           whether each key on this stick can be opened, signs, and is the right one
  python3 -I STICK/update-keys.py finish          once, when 0.1.10 is published: checks both sticks and then takes the old key away from GitHub

Every PC with TGOS accepts an update only with a signature of a key that its version names. Whoever has such a key, and the project's address on GitHub, has every PC. So these keys are
on no PC and not on GitHub (D-360, docs/decisions.md): the working stick has the main keys and is plugged in for the minutes of a release; the safe stick has all of them and stays in
another place. Each stick has a passphrase of its own, on paper. `sign` runs from the stick, never from a checkout, which a stolen GitHub login could change.

It needs a person at a terminal, and Python with the module `cryptography`, which TGOS has. No key is ever shown or written outside the sticks, except the one for developer builds,
which goes to GitHub.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import gzip
import hashlib
import json
import os
import re
import secrets
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, poly1305, serialization
from cryptography.hazmat.primitives.asymmetric import ec

GITHUB, NAMESPACE = "mattgrass2001-bit/tgos", "ghcr.io/mattgrass2001-bit"
RAW, REGISTRY = f"https://raw.githubusercontent.com/{GITHUB}", "https://ghcr.io"
IMAGES = ("tgos", "tgos-nvidia")
FOLDER = "TGOS-update-keys"                                 # on each stick
PKI = "etc/pki/containers/"
OLD_SECRET, DEV_SECRET = "TGOS_SIGNING_KEY", "TGOS_DEV_SIGNING_KEY"
# The keys of 0.1.6 to 0.1.10: the main one and the spare. PCs with those versions know no others.
FIRST = {"first-main": "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEBC3GTF9UImqWU8hPmTG4zAFn/koYl4hQu6uBjlvp3kYI4lm6NEbPoRvlKWRHhd3suBEESK+hSBzT2tebSjgQXg==",
         "first-spare": "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE1KJirVBIe33zrC5SIOndEzCbk/g0p3QloDgfOGih2KkoPjRYc8KGeZRlyinx5jba7qzw1HCELYhG4WxfcaKtCQ=="}
SAFE, WORK = ("main", "spare", "first-main", "first-spare"), ("main", "first-main")
SIGNS = ("main", "first-main")                              # what `sign` uses: the new key, and the first one for PCs with 0.1.6 to 0.1.10 (D-177)
LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"                # no I, L, O, U
PROOF = "TGOS update key %s. This text only shows that the private half exists and can be opened (docs/update-keys.md)."


class Stop(Exception):
    """A reason to stop, for the person."""


def say(text: str = "") -> None:
    print(text, flush=True)


# --- keys ---------------------------------------------------------------------------------------------------------------------------------------------------------------------
def public_text(key) -> str:
    """The public half as one line of base64, as in FIRST."""
    key = key.public_key() if isinstance(key, ec.EllipticCurvePrivateKey) else key
    return base64.b64encode(key.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).decode()


def pem(public: str) -> bytes:
    """The key file of the image (etc/pki/containers/*.pub) for a public half in one line, byte for byte as skopeo writes it."""
    return f"-----BEGIN PUBLIC KEY-----\n{public[:64]}\n{public[64:]}\n-----END PUBLIC KEY-----\n".encode()


def sign(key: ec.EllipticCurvePrivateKey, data: bytes) -> str:
    return base64.b64encode(key.sign(data, ec.ECDSA(hashes.SHA256()))).decode()


def good(public: str, data: bytes, signature: str) -> bool:
    try:
        serialization.load_der_public_key(base64.b64decode(public)).verify(base64.b64decode(signature), data, ec.ECDSA(hashes.SHA256()))
        return True
    except (InvalidSignature, ValueError):
        return False


def _salsa(state: list[int]) -> list[int]:
    """The 20 rounds of Salsa20, without the last addition."""
    x = list(state)
    for _ in range(10):
        for a, b, c, d in ((0, 4, 8, 12), (5, 9, 13, 1), (10, 14, 2, 6), (15, 3, 7, 11), (0, 1, 2, 3), (5, 6, 7, 4), (10, 11, 8, 9), (15, 12, 13, 14)):
            for to, p, q, n in ((b, a, d, 7), (c, b, a, 9), (d, c, b, 13), (a, d, c, 18)):
                v = (x[p] + x[q]) & 0xFFFFFFFF
                x[to] ^= ((v << n) | (v >> (32 - n))) & 0xFFFFFFFF
    return x


def secretbox_open(key: bytes, nonce: bytes, box: bytes) -> bytes | None:
    """NaCl's secretbox (XSalsa20 and Poly1305), which `skopeo generate-sigstore-key` closes its key files with; `cryptography` does not have it. None: another key, or changed data."""
    c, k, n = struct.unpack("<4I", b"expand 32-byte k"), struct.unpack("<8I", key), struct.unpack("<6I", nonce)
    x = _salsa([c[0], *k[:4], c[1], *n[:4], c[2], *k[4:], c[3]])
    k = [x[i] for i in (0, 5, 10, 15, 6, 7, 8, 9)]                                          # HSalsa20: the key for this nonce
    stream = b""
    for block in range((32 + len(box) - 16 + 63) // 64):
        start = [c[0], *k[:4], c[1], n[4], n[5], block, 0, c[2], *k[4:], c[3]]
        stream += struct.pack("<16I", *((a + b) & 0xFFFFFFFF for a, b in zip(_salsa(start), start)))
    try:
        poly1305.Poly1305.verify_tag(stream[:32], box[16:], box[:16])
    except InvalidSignature:
        return None
    return bytes(a ^ b for a, b in zip(box[16:], stream[32:]))


COSIGN = re.compile(rb"-{5}BEGIN ENCRYPTED (?:COSIGN|SIGSTORE) PRIVATE KEY-{5}(.+?)-{5}END ENCRYPTED (?:COSIGN|SIGSTORE) PRIVATE KEY-{5}", re.S)


def open_cosign(body: bytes, passphrase: bytes) -> ec.EllipticCurvePrivateKey | None:
    """The key in a file of `skopeo generate-sigstore-key` (BODY: the base64 between its first and last line), or None if PASSPHRASE is not its passphrase."""
    doc = json.loads(base64.b64decode(b"".join(body.split())))
    p = doc["kdf"]["params"]
    if doc["kdf"]["name"] != "scrypt" or doc["cipher"]["name"] != "nacl/secretbox":
        raise Stop(f"a key file has a form that this program does not know ({doc['kdf']['name']}, {doc['cipher']['name']})")
    key = hashlib.scrypt(passphrase, salt=base64.b64decode(doc["kdf"]["salt"]), n=p["N"], r=p["r"], p=p["p"], maxmem=256 * p["N"] * p["r"], dklen=32)
    der = secretbox_open(key, base64.b64decode(doc["cipher"]["nonce"]), base64.b64decode(doc["ciphertext"]))
    return None if der is None else serialization.load_der_private_key(der, None)


def new_passphrase() -> str:
    """Twenty letters and digits, 100 bits."""
    s = "".join(secrets.choice(LETTERS) for _ in range(20))
    return "-".join(s[i:i + 4] for i in range(0, 20, 4))


def as_written(typed: str) -> bytes:
    """What a person typed from paper: small letters, spaces and dashes do not count, and O, I and L are 0 and 1."""
    return re.sub(r"[\s-]", "", typed).upper().translate(str.maketrans("OIL", "011")).encode()


# --- a stick ------------------------------------------------------------------------------------------------------------------------------------------------------------------
class Stick:
    """The folder of one stick: keys.json (nothing secret: which keys there are, and their public halves) and NAME.key (closed with the stick's passphrase)."""
    def __init__(self, folder: Path):
        self.folder = folder
        try:
            self.about = json.loads((folder / "keys.json").read_text())
        except (OSError, ValueError) as e:
            raise Stop(f"{folder} is not a folder that this program made: {e}") from None
        self.kind, self.id, self.public = self.about["stick"], self.about["id"], self.about["public"]

    def open(self, passphrase: bytes) -> dict[str, ec.EllipticCurvePrivateKey]:
        """Every key that belongs on this stick, read now, opened, tried, and compared with its public half."""
        keys = {}
        for name in SAFE if self.kind == "safe" else WORK:
            try:
                key = serialization.load_pem_private_key((self.folder / f"{name}.key").read_bytes(), passphrase)
            except OSError as e:
                raise Stop(f"the key {name} is missing on the {self.kind} stick: {e}") from None
            except (ValueError, TypeError):
                raise Stop(f"the key {name} cannot be opened: the passphrase is not the one of the {self.kind} stick, or the file is damaged") from None
            want = FIRST.get(name, self.public[name])
            text = (PROOF % want).encode()
            if public_text(key) != want or not good(want, text, sign(key, text)):
                raise Stop(f"the file {name}.key is another key than it should be")
            keys[name] = key
        return keys


def write_stick(top: Path, kind: str, keys: dict[str, ec.EllipticCurvePrivateKey], public: dict[str, str], passphrase: bytes) -> Stick:
    folder = top / FOLDER
    try:
        folder.mkdir()
    except FileExistsError:
        raise Stop(f"{folder} is there already. This program never writes over keys: take another stick, or look what is in it") from None
    files = {f"{name}.key": keys[name].private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(passphrase))
             for name in (SAFE if kind == "safe" else WORK)}
    if kind == "safe":
        files["to-print.txt"] = ("TGOS update keys, the safe copy. Print this page and keep it away from the passphrase: with the passphrase, these lines are the keys.\n\n"
                                 + "\n".join(f"{n}\n{t.decode()}" for n, t in files.items())).encode()
    files["keys.json"] = (json.dumps({"stick": kind, "id": secrets.token_hex(8), "made": time.strftime("%Y-%m-%d"), "public": public}, indent=1) + "\n").encode()
    files["READ-ME.txt"] = (f"The {'safe' if kind == 'safe' else 'working'} copy of the keys that sign TGOS's updates.\n"
                            + ("Keep it in another place than the working stick, and use it only when that one is lost.\n" if kind == "safe" else
                               "Plug it in only to sign a release:   python3 -I update-keys.py sign VERSION DIGEST DIGEST\n")
                            + "The passphrase is on paper, not here. Try both once a year:   python3 -I update-keys.py check\n"
                            "Without any of these keys no PC with TGOS can ever get an update again. The guide: docs/update-keys.md in the project.\n").encode()
    files["update-keys.py"] = Path(__file__).read_bytes()
    for name, data in files.items():
        with open(folder / name, "xb") as f:
            with contextlib.suppress(OSError):                      # the file systems of most sticks have no rights
                os.fchmod(f.fileno(), 0o600)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    return Stick(folder)


# --- the person ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def typed(question: str) -> str:
    """Something secret, typed from paper. It is visible while it is typed, because nobody types twenty letters blindly, and then disappears."""
    text = input(question)
    print("\033[1A\033[2K", end="", flush=True)
    return text


def ask(question: str, word: str) -> None:
    """Go on only with WORD."""
    if input(f"{question} Type {word} and press Enter to go on: ").strip().lower() != word:
        raise Stop("stopped, as asked")


def ask_passphrase(stick: Stick) -> dict[str, ec.EllipticCurvePrivateKey]:
    for left in (2, 1, 0):
        try:
            return stick.open(as_written(typed(f"Passphrase of the {stick.kind} stick, from the paper: ")))
        except Stop as e:
            say(f"  {e}")
            if not left:
                raise Stop("three wrong tries. Nothing was changed") from None
    raise AssertionError


def drives() -> list[Path]:
    """Where USB sticks appear."""
    return sorted(p for top in Path("/run/media").glob("*") for p in top.glob("*") if os.path.ismount(p)) if Path("/run/media").is_dir() else []


def same_disk(a: Path, b: Path) -> bool:
    return os.stat(a).st_dev == os.stat(b).st_dev


def choose_stick(what: str, others: list[Path]) -> Path:
    say(f"\nPlug in {what}. It needs a few kilobytes of room; the files on it stay.")
    while True:
        input("Press Enter when it is plugged in and its window or message has appeared: ")
        found = [d for d in drives() if d not in others]
        for i, d in enumerate(found, 1):
            say(f"  {i}  {d.name}  ({shutil.disk_usage(d).total / 1e9:.0f} GB, {d})")
        got = input("Its number, or its folder, or nothing to look again: ").strip()
        path = found[int(got) - 1] if got.isdigit() and 0 < int(got) <= len(found) else Path(got) if got.startswith("/") else None
        if path is None or not path.is_dir():
            say("  No stick was chosen.")
        elif any(same_disk(path, o) for o in [*others, Path.home()] if o.exists()):
            say("  That is this PC's own disk, or the stick that was used before. The two copies must be on two different sticks.")
        else:
            return path


def plugged_again(stick: Stick) -> Stick:
    """Read what is really on the stick, not what this PC remembers of it."""
    say(f"\nNow take the {stick.kind} stick out (in the file manager: Safely Remove) and plug it in again.")
    seen_gone = False
    end = time.monotonic() + 1800
    while time.monotonic() < end:
        now = next((d for d in [stick.folder.parent, *drives()] if is_stick(d / FOLDER, stick.id)), None)
        if now is None:
            if not seen_gone:
                say("  It is out.")
            seen_gone = True
        elif seen_gone:
            say("  It is back.")
            return Stick(now / FOLDER)
        time.sleep(0.5)
    raise Stop(f"the {stick.kind} stick did not come back within half an hour")


def is_stick(folder: Path, number: str) -> bool:
    try:
        return Stick(folder).id == number
    except Stop:
        return False


def give_passphrase(kind: str) -> bytes:
    new = new_passphrase()
    say(f"\nThe passphrase of the {kind.upper()} stick. Write it on paper now, with the word \"{kind}\". Without it the stick is worth nothing, and nobody can help.\n\n      {new}\n")
    input("Press Enter when it is on paper. It then disappears from the screen: ")
    print("\033[2J\033[3J\033[H", end="", flush=True)
    while as_written(typed(f"Type it from the paper ({kind} stick): ")) != as_written(new):
        say(f"  That is not it. It was:   {new}   Correct the paper.")
        input("Press Enter when the paper is right: ")
        print("\033[2J\033[3J\033[H", end="", flush=True)
    return as_written(new)


# --- the present keys -------------------------------------------------------------------------------------------------------------------------------------------------------------
def present_keys(folder: Path) -> dict[str, ec.EllipticCurvePrivateKey]:
    """The keys of 0.1.6 to 0.1.10 in FOLDER, whatever their files are called: each closed key is tried with each short text file and with the line before it (the form of GitHub's secret)."""
    texts = [f.read_bytes() for f in sorted(folder.rglob("*")) if f.is_file() and not f.is_symlink() and f.stat().st_size < 1 << 16]
    closed = {m[1]: None for t in texts for m in COSIGN.finditer(t)}
    phrases = {line: None for t in texts for line in [*(t.splitlines() if len(t) < 1000 and b"-----" not in t else []), *(t.splitlines()[:1] if COSIGN.search(t) else [])] if 0 < len(line) < 200}
    phrases = {p: None for line in phrases if not line.startswith(b"-----") for p in (line, line.strip())}
    found: dict[str, ec.EllipticCurvePrivateKey] = {}
    names = {v: k for k, v in FIRST.items()}
    for body in closed:
        key = next((k for p in phrases if (k := open_cosign(body, p))), None)
        while key is None:
            phrase = typed("A key in the folder needs a passphrase that is not in the folder. Type it, or nothing to leave this key out: ").encode()
            if not phrase:
                break
            key = open_cosign(body, phrase)
        if key and (name := names.get(public_text(key))):
            found[name] = key
    return found


# --- make ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def developer_key() -> tuple[str, bytes, ec.EllipticCurvePrivateKey]:
    """(public half, the text for GitHub's secret, the key), made by skopeo, whose files GitHub's job reads. In a folder in memory, which is deleted."""
    top = Path(f"/run/user/{os.getuid()}")
    with tempfile.TemporaryDirectory(dir=top if top.is_dir() else None) as d:
        phrase = secrets.token_urlsafe(32)
        (Path(d) / "pass").write_text(phrase + "\n")
        try:
            subprocess.run(["skopeo", "generate-sigstore-key", "--output-prefix", f"{d}/dev", "--passphrase-file", f"{d}/pass"], check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as e:
            raise Stop(f"skopeo could not make the key for developer builds: {getattr(e, 'stderr', b'') or e}") from None
        closed = (Path(d) / "dev.private").read_bytes()
    key = open_cosign(COSIGN.search(closed)[1], phrase.encode())
    return public_text(key), phrase.encode() + b"\n" + closed, key


def to_github(secret: bytes, work: Path) -> None:
    say(f"\nThe key for developer builds goes to GitHub, as the new secret {DEV_SECRET}. Nothing else changes there.")
    if input("Send it now with the program gh? [Y/n] ").strip().lower() in ("", "y", "yes"):
        try:
            p = subprocess.run(["gh", "secret", "set", DEV_SECRET, "--repo", GITHUB], input=secret, capture_output=True)
            if p.returncode == 0:
                return say("  GitHub has it.")
            say(f"  gh could not do it: {p.stderr.decode(errors='replace').strip()[:300]}")
        except OSError as e:
            say(f"  gh is not here ({e}).")
    file = work / "developer-key-for-github.txt"
    file.write_bytes(secret)
    say(f"  By hand: open https://github.com/{GITHUB}/settings/secrets/actions/new , name it {DEV_SECRET}, paste the whole text of\n  {file}\n  and then delete that file.")


def make(a) -> None:
    say("This makes the new keys for TGOS's updates and copies the present ones, on two USB sticks. It takes about five minutes.\n"
        "You need two USB sticks, paper and a pen. Nothing is deleted, on this PC or on GitHub, and PCs with TGOS notice nothing.")
    ask("\nReady?", "yes")
    say("\n1 of 5: the present keys")
    while True:
        old = Path(re.sub(r"^['\"]|['\"]$", "", a.old or input("The folder with the present keys (\"TGOS signing keys\"; you can drag it from the file manager into this window): ").strip())).expanduser()
        a.old = None
        if not old.is_dir():
            say(f"  There is no folder {old}.")
            continue
        keys = present_keys(old)
        for name, what in (("first-main", "main key"), ("first-spare", "spare key")):
            say(f"  the {what}: " + ("found, it opens, and it is the one that PCs know" if name in keys else "NOT FOUND in this folder"))
        if set(keys) == set(FIRST):
            break
        say("  Both are needed: PCs with 0.1.6 to 0.1.10 know only these two.")
    for name in ("main", "spare"):
        keys[name] = ec.generate_private_key(ec.SECP256R1())
    public = {n: public_text(keys[n]) for n in SAFE}
    dev, secret, dev_key = developer_key()
    public["developer"] = dev
    say("\n2 of 5: the passphrases, one for each stick")
    phrases = {kind: give_passphrase(kind) for kind in ("safe", "working")}
    tops: list[Path] = []
    for step, kind, what in ((3, "safe", "the SAFE stick, which will stay in another place"), (4, "working", "the WORKING stick, for the releases")):
        say(f"\n{step} of 5: the {kind} stick")
        top = choose_stick(what, tops)
        stick = plugged_again(write_stick(top, kind, keys, public, phrases[kind]))
        ask_passphrase(stick)
        tops.append(stick.folder.parent)
        say(f"  The {kind} stick is good: every key on it was read back, opened with the paper's passphrase, and has signed.")
    say("\n5 of 5: GitHub, and the public halves")
    to_github(secret, tops[1] / FOLDER)
    out = output_folder(a.out) / "update-keys.json"
    named = {**{n: keys[n] for n in SAFE}, "developer": dev_key}
    out.write_text(json.dumps({"made": time.strftime("%Y-%m-%d"), "public": public, "proofs": {n: sign(k, (PROOF % public[n]).encode()) for n, k in named.items()}}, indent=1) + "\n")
    say(f"  The public halves, with a proof for each key, are in\n  {out}\n  They are not secret. The project puts them into the next version (tools/new-update-keys.py).\n\n"
        "Done. Take both sticks out, and put the safe one and its paper in two other places.\n"
        "The old folder and GitHub's old key stay until 0.1.10 is published. Then run:   python3 -I update-keys.py finish   from the working stick.")


def output_folder(given: str | None) -> Path:
    """Where the project finds a file that is not secret: release/ in its checkout, if there is one."""
    release = Path.home() / "tgos/release"
    return Path(given) if given else release if (release / "tested-images.json").is_file() else Path.home()


# --- sign -------------------------------------------------------------------------------------------------------------------------------------------------------------------------
class Registry:
    """The published images, read without a login. Everything that is asked for by its digest is checked against it."""
    TYPES = "application/vnd.oci.image.manifest.v1+json,application/vnd.docker.distribution.manifest.v2+json"

    def __init__(self, name: str):
        self.repo = NAMESPACE.split("/", 1)[1] + "/" + name
        with urllib.request.urlopen(f"{REGISTRY}/token?scope=repository:{self.repo}:pull", timeout=60) as r:
            self.token = json.load(r)["token"]

    def open(self, kind: str, what: str):
        return urllib.request.urlopen(urllib.request.Request(f"{REGISTRY}/v2/{self.repo}/{kind}/{what}", headers={"Authorization": f"Bearer {self.token}", "Accept": self.TYPES}), timeout=120)

    def read(self, kind: str, digest: str) -> bytes:
        with self.open(kind, digest) as r:
            data = r.read(1 << 24)
        if "sha256:" + hashlib.sha256(data).hexdigest() != digest:
            raise Stop(f"{self.repo}@{digest}: the registry sent something else")
        return data

    def files(self, digest: str, wanted: re.Pattern) -> dict[str, bytes]:
        """The small files of one layer whose path fits WANTED."""
        found = {}
        with self.open("blobs", digest) as r, tempfile.TemporaryFile() as f:
            h = hashlib.sha256()
            while chunk := r.read(1 << 20):
                h.update(chunk)
                f.write(chunk)
            if "sha256:" + h.hexdigest() != digest:
                raise Stop(f"{self.repo}@{digest}: the registry sent something else")
            f.seek(0)
            with gzip.open(f) as g, tarfile.open(fileobj=g, mode="r|") as t:
                for m in t:
                    path = m.name.removeprefix("./")
                    if wanted.fullmatch(path):
                        found[path] = t.extractfile(m).read(1 << 20) if m.isreg() else b"not a file"
        return found


OF_THE_RULE = re.compile(r"(usr/)?etc/(containers/policy\.json|pki/containers/.*tgos.*)|usr/share/tgos/update-rules\.json|((usr/)?etc|usr/share|(usr/)?etc/(containers|pki|pki/containers)|usr/share/tgos)/\.wh\..*")


def rule_in(registry: Registry, manifest: dict) -> dict[str, bytes]:
    """The files of the rule for updates in an image: from its last layers, which are TGOS's own; the last layer that has one counts. The base is not read."""
    found: dict[str, bytes] = {}
    for layer in reversed(manifest["layers"]):
        if not layer["mediaType"].endswith("+gzip"):
            raise Stop(f"a layer of the image has a form that this program does not know ({layer['mediaType']})")
        found = registry.files(layer["digest"], OF_THE_RULE) | found
        if "etc/containers/policy.json" in found and "usr/share/tgos/update-rules.json" in found:
            return found
    raise Stop("the image has no rule for updates")


def expected_rules(public: dict[str, str]) -> tuple[dict, dict[str, bytes]]:
    """The rule for updates and the key files that an image with the keys PUBLIC must have (data/update-source.json, image/build/update-source.py)."""
    rule = lambda *names: [{"type": "sigstoreSigned", "keyPaths": [f"/{PKI}{n}" for n in names], "signedIdentity": {"type": "matchRepository"}}]
    main, spare, dev = "tgos-updates.pub", "tgos-updates-backup.pub", "tgos-dev.pub"
    return ({NAMESPACE: rule(main, spare), **{f"{NAMESPACE}/{n}-dev": rule(dev, main, spare) for n in IMAGES}},
            {PKI + main: pem(public["main"]), PKI + spare: pem(public["spare"]), PKI + dev: pem(public["developer"])})


def check_rule(files: dict[str, bytes], public: dict[str, str]) -> None:
    """Stop unless the image makes PCs trust exactly the keys of this stick: with a foreign key in it, a signature would hand every PC to its owner, for good."""
    rules, keys = expected_rules(public)
    policy = json.loads(files["etc/containers/policy.json"])
    ours = {s: r for s, r in policy["transports"]["docker"].items() if s.startswith(NAMESPACE)}
    if policy.get("default") != [{"type": "reject"}] or ours != rules or json.loads(files["usr/share/tgos/update-rules.json"]) != rules:
        raise Stop("the image's rule for updates is not the one that belongs to the keys of this stick")
    for path, data in keys.items():
        if files.get(path) != data:
            raise Stop(f"the image has another key in /{path} than this stick. Do NOT sign it: PCs would trust that key from then on")
    if other := sorted(set(files) - set(keys) - {"etc/containers/policy.json", "usr/share/tgos/update-rules.json"}):
        raise Stop(f"the image has files next to the rule for updates that do not belong there: {', '.join(other)}")


def number(version: str) -> tuple[int, ...]:
    return tuple(int(x) for x in version.split("."))


def left_behind(tested: dict, version: str, signers: list[str]) -> list[str]:
    """The versions up to VERSION whose PCs would refuse a version signed with SIGNERS (public halves)."""
    return sorted((v for v, e in tested.items() if number(v) <= number(version) and not set(e["keys"]) & {base64.b64encode(pem(s)).decode() for s in signers}), key=number)


def fetch(url: str) -> bytes:
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return r.read(1 << 24)
    except urllib.error.HTTPError as e:
        raise Stop(f"{url}: {e}") from None


def signed_text(name: str, version: str, digest: str) -> bytes:
    """What a signature is made for: this digest, under this name. PCs compare the name's repository and the digest."""
    return json.dumps({"critical": {"identity": {"docker-reference": f"{NAMESPACE}/{name}:{version}"}, "image": {"docker-manifest-digest": digest},
                                    "type": "cosign container image signature"}, "optional": {"creator": "tools/update-keys.py"}}).encode()


def sign_version(a) -> None:
    if not re.fullmatch(r"\d+\.\d+\.\d+", a.version):
        raise Stop(f"{a.version!r} is not a version like 0.9.0")
    stick = Stick(Path(a.keys) if a.keys else Path(__file__).resolve().parent)
    say(f"Version {a.version}, with the keys of the {stick.kind} stick.")
    tested = json.loads(Path(a.tested).read_bytes() if a.tested else fetch(f"{RAW}/v{a.version}/release/tested-images.json"))
    if a.version not in tested:
        raise Stop(f"{a.version} is not in the list of tested images: it has not passed its release test")
    digests = {n: tested[a.version][n] for n in IMAGES}
    for name, begins in zip(IMAGES, a.digest):
        if not re.fullmatch(r"(sha256:)?[0-9a-f]{12,64}", begins) or not digests[name].startswith("sha256:" + begins.removeprefix("sha256:")):
            raise Stop(f"GitHub says that the tested {name} {a.version} is {digests[name]}, and you were told {begins}. Do NOT sign: somebody may have changed it")
    log = stick.folder / "signed.json"
    signed = json.loads(log.read_text()) if log.exists() else {}
    if signed.get(a.version, digests) != digests:
        raise Stop(f"this stick has signed OTHER images as {a.version} before. A published version never changes: something is wrong, do not sign")
    names = a.use or list(SIGNS)
    if missing := [n for n in names if n not in (SAFE if stick.kind == "safe" else WORK)]:
        raise Stop(f"this stick has no key {', '.join(missing)}")
    behind = left_behind(tested, a.version, [stick.public[n] for n in names])
    if behind != sorted(a.leave_behind or [], key=number):
        raise Stop(f"PCs with {', '.join(behind) or 'no version'} would refuse this signature and get no update any more. If that is meant: --leave-behind {' '.join(behind)}" if behind
                   else "--leave-behind names versions that this signature does reach")
    for name, digest in digests.items():
        say(f"  reading {name} as GitHub built it ...")
        registry = Registry(name)
        manifest = json.loads(registry.read("manifests", digest))
        label = json.loads(registry.read("blobs", manifest["config"]["digest"]))["config"]["Labels"].get("io.tgos.version")
        if label != a.version:
            raise Stop(f"{name}@{digest} says that it is version {label}")
        check_rule(rule_in(registry, manifest), stick.public)
        say(f"    it is {name} {a.version}, it is the tested one ({digest[7:19]}...), and PCs will trust exactly the keys of this stick with it")
    keys = ask_passphrase(stick)
    doc = {"version": a.version, "leaves_behind": behind, "images": {}}
    for name, digest in digests.items():
        text = signed_text(name, a.version, digest)
        made = [{"key": n, "payload": base64.b64encode(text).decode(), "signature": sign(keys[n], text)} for n in names]
        if not all(good(FIRST.get(n, stick.public[n]), text, s["signature"]) for n, s in zip(names, made)):
            raise Stop("a signature that was just made is not good")
        doc["images"][name] = {"digest": digest, "signatures": made}
    out = output_folder(a.out)
    out = out / "signatures" if (out / "tested-images.json").is_file() else out
    out.mkdir(exist_ok=True)
    (out / f"{a.version}.json").write_text(json.dumps(doc, indent=1) + "\n")
    signed[a.version] = digests
    log.write_text(json.dumps(signed, indent=1) + "\n")
    say(f"\nSigned. The file {out / (a.version + '.json')} holds nothing secret; the project adds it, and GitHub publishes {a.version} with it.\nTake the stick out now.")


# --- check and finish ------------------------------------------------------------------------------------------------------------------------------------------------------------
def check(a) -> Stick:
    stick = Stick(Path(a.keys) if a.keys else Path(__file__).resolve().parent)
    names = ask_passphrase(stick)
    say(f"The {stick.kind} stick is good. Each of its keys opens, signs, and is the right one: {', '.join(names)}.")
    return stick


def finish(a) -> None:
    say("This takes the present signing key away from GitHub. First both sticks are tried: GitHub cannot give a key back.")
    newest = json.loads(fetch(f"{RAW}/main/release/tested-images.json"))
    registry = Registry("tgos")
    try:
        with registry.open("manifests", "stable") as r:
            now = "sha256:" + hashlib.sha256(r.read(1 << 24)).hexdigest()
    except urllib.error.HTTPError as e:
        raise Stop(f"the version that PCs get now cannot be read: {e}") from None
    version = next((v for v, e in newest.items() if e["tgos"] == now), None)
    if version is None or number(version) < (0, 1, 10):
        raise Stop(f"PCs get {version or 'a version that is not in the list'} today. 0.1.10 is signed with that key on GitHub: wait until PCs get 0.1.10. Nothing was changed")
    if not json.loads(fetch(f"{RAW}/dev/data/update-source.json"))["dev"].get("keys"):
        raise Stop("the developer builds are still signed with that key: the new public keys are not in the project yet. Nothing was changed")
    say(f"PCs get {version}, and the developer builds have their own key, so GitHub needs this one no more.")
    first = check(a)
    say(f"\nNow the {'safe' if first.kind == 'working' else 'working'} stick. Plug it in too.")
    while True:
        input("Press Enter when it is plugged in: ")
        second = next((s for d in ([Path(a.other)] if a.other else drives()) if (d / FOLDER / "keys.json").exists() and (s := Stick(d / FOLDER)).id != first.id), None)
        if second and second.kind != first.kind and second.public == first.public:
            break
        say("  The other stick of this pair is not there.")
    ask_passphrase(second)
    say(f"The {second.kind} stick is good, too.")
    ask(f"\nDelete the secret {OLD_SECRET} on GitHub now?", "delete")
    p = subprocess.run(["gh", "secret", "delete", OLD_SECRET, "--repo", GITHUB], capture_output=True, text=True)
    if p.returncode:
        raise Stop(f"gh could not do it: {p.stderr.strip()[:300]}\nBy hand: https://github.com/{GITHUB}/settings/secrets/actions , the bin next to {OLD_SECRET}")
    left = subprocess.run(["gh", "secret", "list", "--repo", GITHUB, "--json", "name", "--jq", ".[].name"], capture_output=True, text=True)
    if left.returncode or OLD_SECRET in left.stdout.split():
        raise Stop(f"GitHub still names {OLD_SECRET}: look at https://github.com/{GITHUB}/settings/secrets/actions")
    say(f"GitHub has only these secrets now: {', '.join(left.stdout.split()) or 'none'}.\n\n"
        "The last step is yours: delete the folder \"TGOS signing keys\" on this PC, empty the bin, and delete other copies of it (a backup, a cloud folder).\n"
        "Then take both sticks out and put the safe one back in its place.")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    m = sub.add_parser("make")
    m.add_argument("--old", help="the folder with the present keys")
    m.add_argument("--out", help="the folder for the file with the public halves")
    s = sub.add_parser("sign")
    s.add_argument("version")
    s.add_argument("digest", nargs=2, help="the digest of tgos and of tgos-nvidia, or their first 12 characters, from the record of the release test")
    s.add_argument("--with", dest="use", action="append", choices=SAFE, metavar="KEY", help=f"sign with these keys instead of {' and '.join(SIGNS)}: {', '.join(SAFE)}")
    s.add_argument("--leave-behind", nargs="+", metavar="VERSION", help="PCs with exactly these versions will get no update any more")
    s.add_argument("--tested", help="release/tested-images.json from here, not from the version's tag on GitHub")
    s.add_argument("--out", help="the folder for VERSION.json")
    f = sub.add_parser("finish")
    f.add_argument("--other", help="where the other stick is")
    for p in (s, f, sub.add_parser("check")):
        p.add_argument("--keys", help=f"the folder {FOLDER} of the stick (as a rule the one this program is in)")
    a = ap.parse_args(argv)
    try:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise Stop("these keys are used only by a person at a terminal (CONTRIBUTING.md, rule 6)")
        {"make": make, "sign": sign_version, "check": check, "finish": finish}[a.do](a)
        return 0
    except Stop as e:
        say(f"\nSTOP: {e}.")
        return 1
    except (KeyboardInterrupt, EOFError):
        say("\nSTOP: stopped by you.")
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
