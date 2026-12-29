#!/usr/bin/env python3
"""The private keys that sign TGOS's updates: make them, check them, sign a version. ONLY BY HAND, by the maintainer (CONTRIBUTING.md, rule 6). The guide is docs/update-keys.md.

  python3 -I tools/update-keys.py make            once: new keys on two USB sticks, and the key for developer builds. Nothing is deleted, and nobody needs the first keys for it.
                                                  With --one-stick the safe copy is a closed file for a cloud drive
  python3 -I STICK/update-keys.py sign VERSION DIGEST DIGEST
                                                  for each release: sign the images that GitHub has built, a few minutes. It writes VERSION.json, which holds nothing secret. The two
                                                  whole digests come from the PC that ran the release test. Whoever has stolen a GitHub login can change what stands on GitHub
  python3 -I STICK/update-keys.py check           whether each key on this stick can be opened, signs, and is the right one. A safe copy that is a file is looked at too
  python3 -I tools/update-keys.py copy --keys COPY
                                                  a new stick from a copy that is left (a stick's folder, or the file), when a stick is lost or broken, or when a second one is there

Every PC with TGOS accepts an update only with a signature of a key that its version names. Whoever has such a key, and the project's address on GitHub, has every PC. So the keys of the
version after 0.1.10 and later ones are on no PC and not on GitHub (D-360, docs/decisions.md): the working stick has the main key and is plugged in for the minutes of a release; the safe stick has the
spare, too, and stays in another place. Each stick has a passphrase of its own, on paper. `sign` runs from the stick, never from a checkout, which a stolen GitHub login could change. Who has only one
stick keeps the safe copy as a file in a cloud drive (D-361).

PCs with 0.1.6 to 0.1.10 know only the first keys. The first main key is a secret on GitHub, and GitHub's job signs along with it for those PCs (D-363). GitHub cannot give it back, so nothing in this
program can delete or replace it.

It needs a person at a terminal, and Python with the module `cryptography`, which TGOS has. No open key is ever shown or written, except the one for developer builds, which goes to
GitHub closed, with its passphrase.
"""
from __future__ import annotations

import argparse
import base64
import contextlib
import ctypes
import errno
import fcntl
import gzip
import hashlib
import http.client
import io
import json
import os
import posixpath
import re
import resource
import secrets
import shlex
import shutil
import signal
import struct
import subprocess
import sys
import tarfile
import tempfile
import termios
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes, poly1305, serialization
from cryptography.hazmat.primitives.asymmetric import ec

GITHUB, NAMESPACE = "mattgrass2001-bit/tgos", "ghcr.io/mattgrass2001-bit"
RAW, REGISTRY = f"https://raw.githubusercontent.com/{GITHUB}", "https://ghcr.io"
IMAGES = ("tgos", "tgos-nvidia")
FOLDER = "TGOS-update-keys"                                 # on each stick
SAFE_FILE = "TGOS-safe-copy"                                # what is in that folder of the safe copy as one file, for who has one stick only: TGOS-safe-copy-XXXXXX.zip
SEEN = "safe-copy-last-seen.txt"                            # on the stick: the day on which that file came back from its cloud drive and was good
PUBLIC_HALVES = "update-keys.json"                          # what `make` leaves for the project, and on each stick
PKI = "etc/pki/containers/"
OLD_SECRET, DEV_SECRET = "TGOS_SIGNING_KEY", "TGOS_DEV_SIGNING_KEY"
# The public halves of the first keys. PCs with 0.1.6 to 0.1.10 know no others. The main one's private half is GitHub's secret TGOS_SIGNING_KEY, and its job signs along with it (D-363).
FIRST = {"first-main": "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAEBC3GTF9UImqWU8hPmTG4zAFn/koYl4hQu6uBjlvp3kYI4lm6NEbPoRvlKWRHhd3suBEESK+hSBzT2tebSjgQXg==",
         "first-spare": "MFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE1KJirVBIe33zrC5SIOndEzCbk/g0p3QloDgfOGih2KkoPjRYc8KGeZRlyinx5jba7qzw1HCELYhG4WxfcaKtCQ=="}
SAFE, WORK = ("main", "spare"), ("main",)
IN_SAFE_FILE = ("READ-ME.txt", "keys.json", "to-print.txt", *(f"{n}.key" for n in SAFE))
LETTERS = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"                # no I, L, O, U
STARTED = time.strftime("%Y-%m-%d %H:%M")                    # on every paper of this run, so that nobody takes the paper of a run that was stopped for the good one
GUIDE = "docs/update-keys.md, \"When something goes wrong\""
PROGRAM = Path(__file__).read_bytes()                       # as it was started and reviewed. The file can be another one minutes later, or gone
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
            self.kind, self.id, self.public = self.about["stick"], self.about["id"], self.about["public"]
            if self.kind not in ("safe", "working") or not isinstance(self.public, dict) or not set(SAFE) <= set(self.public):
                raise ValueError("its list of keys is not one that this program writes")
        except (OSError, ValueError, KeyError, TypeError) as e:
            file = ". If it is the safe copy as a file, make a stick from it first: update-keys.py copy --keys FILE" if isinstance(e, NotADirectoryError) else ""
            raise Stop(f"{folder} is not a folder that this program made ({e}){file}") from None
        self.name = f"{self.kind} stick"

    def open(self, passphrase: bytes) -> dict[str, ec.EllipticCurvePrivateKey]:
        """Every key that belongs on this stick, read now, opened, tried, and compared with its public half."""
        keys = {}
        for name in SAFE if self.kind == "safe" else WORK:
            try:
                key = serialization.load_pem_private_key((self.folder / f"{name}.key").read_bytes(), passphrase)
            except OSError as e:
                raise Stop(f"the key {name} is missing on the {self.name}: {e}") from None
            except Exception:                                       # a wrong passphrase, or a file that came from outside and can be anything
                raise Stop(f"the key {name} cannot be opened: the passphrase is not the one of the {self.name}, or the file is damaged") from None
            want = self.public[name]
            text = (PROOF % want).encode()
            if public_text(key) != want or not good(want, text, sign(key, text)):
                raise Stop(f"the file {name}.key is another key than it should be")
            keys[name] = key
        return keys


def safe_file(path: Path, digest: str | None) -> Stick:
    """The safe copy as one file (`make --one-stick`). Whoever gets into its place can change it. DIGEST: which file it was, as the stick that was made with it knows it. A stick
    that was made from the file later does not always know it. It then has "" in keys.json."""
    try:
        if path.stat().st_size > 1 << 16:
            raise ValueError("it is too large")
        data = path.read_bytes()
        if digest and hashlib.sha256(data).hexdigest() != digest:
            raise ValueError("it is not, byte for byte, the file that was made with this stick: it comes from another `make`, was damaged on the way, or somebody has changed it")
        z = zipfile.ZipFile(io.BytesIO(data))
        z.filename = str(path)
        if sorted(i.filename for i in z.infolist()) != sorted(f"{FOLDER}/{n}" for n in IN_SAFE_FILE) or any(i.compress_type != zipfile.ZIP_STORED for i in z.infolist()):
            raise ValueError("it does not hold exactly what this program puts there. Somebody has changed it, or packed it again")
        if z.testzip():
            raise ValueError("a part of it does not fit its checksum")
        stick = Stick(zipfile.Path(z, FOLDER + "/"))
        if stick.kind != "safe":
            raise ValueError("it is another copy")
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, Stop) as e:
        raise Stop(f"{path} is not the file with the safe copy, or not as it was ({e})") from None
    stick.name, stick.about["safe_file"] = "safe copy", digest or ""
    return stick


def file_name(digest: str) -> str:
    """Two runs give two names, so that nobody takes the file of a stopped one for the good one."""
    return f"{SAFE_FILE}-{digest[:6] or '…'}.zip"


def seen(stick: Stick) -> None:
    with contextlib.suppress(OSError):                              # the stick may be out already, or full. `sign` then asks for a check too early, not too late
        write(stick.folder / SEEN, (time.strftime("%Y-%m-%d") + "\n").encode())


def command(stick: Stick, what: str) -> str:
    """A line that works in every window: the program on STICK, whose name can have a space."""
    return f"python3 -I {shlex.quote(str(stick.folder / 'update-keys.py'))} {what}"


def last_seen(stick: Stick) -> str:
    """A file can vanish from a cloud drive without a sign, so every release asks for it."""
    try:
        day = (stick.folder / SEEN).read_text().strip()
        old = not -2 * 86400 < time.time() - time.mktime(time.strptime(day, "%Y-%m-%d")) < 60 * 86400      # a day in the future comes from a wrong clock
    except (OSError, ValueError, OverflowError):
        day, old = "", True
    return (f"The safe copy in the cloud drive was last seen good on {day}." if day else "This stick has not seen the safe copy in the cloud drive yet.") + (
        f"\nPLEASE LOOK NOW whether it is still there and good. Leave the stick in for it:\n\n  {command(stick, 'check')}\n\nThen take the stick out (Safely Remove)." if old else f"\n{TAKE_OUT}")


def stick_at(given: str | None) -> Stick:
    """The stick that this program is on, or the folder or file that was GIVEN."""
    here = Path(__file__).resolve().parent
    if not given and not (here / "keys.json").exists():
        raise Stop(f"there are no keys next to this program, in {here}. Start the program that is on the stick, in its folder {FOLDER}, or name the copy with --keys. That says nothing about your keys")
    path = Path(given) if given else here
    if not path.exists():
        raise Stop(f"there is no file or folder {path}. That says nothing about your copy")
    if not path.is_file():
        stick = Stick(path)
        if stick.kind == "safe" and not (path / "update-keys.py").exists():       # the unpacked file. What is made from it has to ask for the file, too
            stick.about["safe_file"] = ""
        return stick
    digest = Stick(here).about.get("safe_file") if (here / "keys.json").exists() else None
    say(f"{path} is on this PC since {time.strftime('%Y-%m-%d %H:%M', time.localtime(path.stat().st_ctime))}. It says nothing about the file that is in the cloud drive today.")
    say("This program is on the stick that was made with the file, and compares them." if digest else
        "This program is not on the stick that was made with the file, so it cannot see whether somebody has changed the file.")
    return safe_file(path, digest)


def closed(kind: str, keys: dict[str, ec.EllipticCurvePrivateKey], public: dict[str, str], passphrase: bytes, digest: str | None, as_file: bool = False) -> dict[str, bytes]:
    """What belongs to a copy, by name. Nothing in it is open."""
    files = {f"{name}.key": keys[name].private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.BestAvailableEncryption(passphrase))
             for name in (SAFE if kind == "safe" else WORK)}
    if kind == "safe":
        files["to-print.txt"] = ("TGOS update keys, the safe copy. Print this page and keep it away from the passphrase: with the passphrase, these lines are the keys.\n"
                                 "A program such as openssl opens them with the passphrase in capital letters and without the dashes.\n\n"
                                 + "\n".join(f"{n}\n{t.decode()}" for n, t in files.items())).encode()
    files["keys.json"] = (json.dumps({"stick": kind, "id": secrets.token_hex(8), "made": time.strftime("%Y-%m-%d"), "public": public}
                                     | ({"safe_file": digest} if digest is not None else {}), indent=1) + "\n").encode()
    files["READ-ME.txt"] = (("The safe copy of the keys that sign TGOS's updates. This file has to stay in this place. Do not delete it.\n"
                             "Every key in it is closed with the passphrase on the papers with the word \"safe\". Never keep that passphrase here or anywhere else online.\n"
                             "There is no program in it. If you find one, somebody has changed this file: do not run it.\n"
                             "How to try it once a year, and how to make a new stick from it: docs/update-keys.md in the project.\n") if as_file else
                            (f"The {kind} copy of the keys that sign TGOS's updates.\n"
                             + ("Keep it in another place than the working stick, and use it only when that one is lost.\n" if kind == "safe" else
                                "Plug it in only to sign a release:   python3 -I update-keys.py sign VERSION DIGEST DIGEST\n"
                                "Use this stick for nothing else. Whoever writes an installer onto it erases it.\n")
                             + "The passphrase is on paper, not here. Try both once a year:   python3 -I update-keys.py check\n"
                             "These commands work in this folder: in the file manager, right-click in it and choose \"Open Terminal Here\".\n"
                             "Another program, such as openssl, needs the passphrase in capital letters and without the dashes.\n"
                             "Without any of these keys no PC with TGOS can ever get an update again. The guide: docs/update-keys.md in the project.\n")).encode()
    return files


ORDER = {"READ-ME.txt": 0, "update-keys.py": 0, "keys.json": 2}         # everything else has a key in it, and comes between: a stick that takes nothing gets no key, and keys.json says that all of them are there
TAKE_OUT = "Take the stick out now (Safely Remove)."
TRASH = "Delete it with Shift and Delete: Delete alone can leave it in the stick's trash."


def write_stick(top: Path, *what, in_use: bool = False) -> Stick:
    """The folder with the keys, or nothing at all. IN_USE: the project has these keys already, so what stays on a stick that fails counts."""
    folder = top / FOLDER
    try:
        folder.mkdir()
    except FileExistsError:
        raise Stop(f"{folder} is there already. This program never writes over keys") from None
    except OSError as e:                                            # full, or read-only since it was chosen
        raise Stop(f"the stick {top.name} takes nothing ({e.strerror}). Nothing was written on it. Take another one") from None
    begun = []
    try:
        for name, data in sorted((closed(*what) | {"update-keys.py": PROGRAM}).items(), key=lambda f: ORDER.get(f[0], 1)):
            begun.append(name)
            write(folder / name, data)
        return Stick(folder)
    except BaseException as e:                                      # Ctrl and C too: half a folder would look like keys
        no_more_signals()
        why = getattr(e, "strerror", None) or (f"{e}" if isinstance(e, Stop) else "stopped by you")
        try:
            shutil.rmtree(folder)
            on_disk(top)
            if usb_disk(top) is None:                               # what is in this PC's memory can be deleted without the stick
                raise OSError(errno.ENODEV, os.strerror(errno.ENODEV))
        except OSError as left:                                     # a stick that has turned read-only, or that was pulled out
            raise Stop(f"the NEW {what[0]} stick could not be written ({why}). {still_there(folder, left, in_use and any(name not in ORDER for name in begun))}") from None
        if isinstance(e, (OSError, Stop)):
            raise Stop(f"the stick could not be written ({why}). The folder on it is deleted again") from None
        raise


def still_there(folder: Path, why: OSError, keys: bool) -> str:
    """What to do with a new stick when what was written so far could not be deleted. KEYS: keys that PCs trust can be on it. (Those of a `make` that stops are worth nothing.)
    The stick itself is not asked for them, because on FAT the folder of one that was pulled out can look empty. Another stick can be plugged in, so each sentence names the NEW one."""
    new = f"the NEW stick ({folder.parent.name})"
    destroy = f"destroy {new}: formatting does not take the keys away for sure"
    try:
        os.listdir(folder)
        gone = usb_disk(folder.parent) is None
    except OSError:
        gone = True
    if gone:
        return (f"It is gone or does not answer, and {'keys can be on it' if keys else 'what is on it is worth nothing'}. Plug {new} in again, with no other stick, and delete the folder {FOLDER} on it, if it is still there then. "
                f"{TRASH}{f' If you cannot, {destroy}' if keys else ''}").rstrip(".")
    if keys:
        return f"Keys are on it, and they cannot be deleted ({why.strerror}). So {destroy}"
    return f"The folder {folder} cannot be deleted ({why.strerror}). What is in it is worth nothing, but take another stick"


def write(file: Path, data: bytes) -> None:
    """The whole file, and really on the disk, or the old one."""
    new = file.with_name(file.name + ".new")
    try:
        with open(new, "wb") as f:
            with contextlib.suppress(OSError):                      # the file systems of most sticks have no rights
                os.fchmod(f.fileno(), 0o600)
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(new, file)
    finally:
        new.unlink(missing_ok=True)
    on_disk(file.parent)


def on_disk(folder: Path) -> None:
    """The whole file system of FOLDER is really on the disk, names and sizes too. On FAT, `fsync` of a file and of its folder is not enough after a change of the name (evidence/update-keys/README.md)."""
    f = os.open(folder, os.O_RDONLY)
    try:
        if ctypes.CDLL(None, use_errno=True).syncfs(f):
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
    finally:
        os.close(f)


# --- the person ---------------------------------------------------------------------------------------------------------------------------------------------------------------
def answer(question: str) -> str:
    """The answer to a question that is no secret. A passphrase that comes here, too early, disappears like one that was asked for."""
    text = input(question).strip()
    if len(as_written(text)) < 16:                                  # no answer to a question of this program is that long
        return text.lower()
    wipe(question.rsplit("\n", 1)[-1] + text)
    say("  That looked like a passphrase, so it is gone from the screen. This program asks for it later, in a line that begins with Passphrase or Type it.")
    return ""


def wipe(line: str) -> None:
    """Take LINE, which was just ended with Enter, off the screen."""
    print(f"\033[{-(-len(line) // (shutil.get_terminal_size().columns or 80))}A\r\033[J", end="", flush=True)


@contextlib.contextmanager
def nothing_typed():
    """What is typed while the program waits is not shown, and is forgotten: it can be the passphrase that comes next."""
    try:
        before = termios.tcgetattr(sys.stdin)
    except (termios.error, OSError, ValueError):                    # no terminal, as in the tests
        yield
        return
    termios.tcsetattr(sys.stdin, termios.TCSANOW, [*before[:3], before[3] & ~termios.ECHO, *before[4:]])
    try:
        yield
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSAFLUSH, before)


def typed(question: str) -> str:
    """Something secret, typed from paper. It is visible while it is typed, because nobody types twenty letters blindly, and then disappears. The window marks what is pasted ("bracketed paste")."""
    mark = "  > "                                                   # on a line of its own, so that it needs one line in every window that is not very narrow
    while True:
        with contextlib.suppress(termios.error, OSError, ValueError):       # an Enter too many at the question before is no answer to this one
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
        print("\033[?2004h", end="", flush=True)
        try:
            text = input(f"{question}\n{mark}")
        except BaseException:                                       # Ctrl and C: what was typed is still on this line
            print("\r\033[J", end="", flush=True)
            raise
        finally:
            print("\033[?2004l", end="", flush=True)
        wipe(mark + re.sub(r"[\0-\x1f\x7f]", "^?", text))            # the window shows such a character as two
        if "\033[20" not in text:
            return text
        say("  That was pasted. Type it from the paper: only that shows that the paper is right. And clear the clipboard, which remembers it: its symbol is next to the clock.")


def ask(question: str, word: str) -> None:
    """Go on only with WORD."""
    if answer(f"{question} Type {word} and press Enter to go on: ") != word:
        raise Stop("stopped, as asked")


def yes(question: str) -> bool:
    """Only a yes is a yes, and only a no is a no."""
    while (said := answer(question)) not in ("y", "yes", "n", "no"):
        say("  Please type yes or no.")
    return said[0] == "y"


def ask_passphrase(stick: Stick, right: bytes | None = None) -> dict[str, ec.EllipticCurvePrivateKey]:
    """RIGHT: the passphrase, if this run knows it. A slip then costs nothing, and a copy that the right one does not open is damaged."""
    if right is not None:
        while as_written(typed(f"Passphrase of the {stick.name}, from the paper: ")) != right:
            say("  That is not it. Look at the word and at the day and time on the paper, and type it again.")
        try:
            return stick.open(right)
        except Stop as e:
            raise Stop(f"{e}. The passphrase was right, so this copy is damaged") from None
    for left in (2, 1, 0):
        try:
            stick.passphrase = as_written(typed(f"Passphrase of the {stick.name}, from the paper: "))
            return stick.open(stick.passphrase)
        except Stop as e:
            say(f"  {e}")
            if not left:
                raise Stop("three wrong tries") from None
    raise AssertionError


def drives() -> list[Path]:
    """Where USB sticks appear."""
    return sorted(p for top in Path("/run/media").glob("*") for p in top.glob("*") if os.path.ismount(p)) if Path("/run/media").is_dir() else []


BLOCK = Path("/sys/dev/block")


def usb_disk(path: Path) -> str | None:
    """The USB stick or disk that PATH is on, by the number that the kernel gives a disk each time it is plugged in. Two partitions of one stick have one number. None: not on USB, or gone."""
    try:
        dev = os.stat(path).st_dev
        node = (BLOCK / f"{os.major(dev)}:{os.minor(dev)}").resolve()
        node = node.parent if (node / "partition").exists() else node
        return (node / "diskseq").read_text().strip() if "/usb" in str(node) else None
    except OSError:
        return None


STICK_RULES = ("The working stick is only for the releases. Move other files off it, plug it into no other PC, and never write an installer onto it: that erases it. Its paper \"working\" lies somewhere else.")
PRIVATELY = "Do it in a private window of the browser: that shows that the file is really there, and that you can sign in."
OPEN = "The desktop does not open a stick by itself: click it in the file manager (Dolphin, on the left), or \"Mount and Open\" in the message that appears."


def choose_stick(what: str, before: list[Stick], used: list[str], only_one: str = "", or_else: str = "") -> Path:
    """The folder of another USB stick than those BEFORE. USED: the numbers of the disks that these were. ONLY_ONE: what to do when there is no other. OR_ELSE: when else a folder with keys may go."""
    say(f"\nPlug in {what}. It needs a few kilobytes of room; the files on it stay.\n{OPEN}")
    while True:
        answer("Press Enter when it is plugged in and open: ")
        ids = [s.id for s in before]
        taken = {*used, *(usb_disk(d) for d in drives() if any(is_stick(d / FOLDER, i) for i in ids))}
        found = [d for d in drives() if usb_disk(d) and usb_disk(d) not in taken]
        for d in drives():
            if usb_disk(d) is None:
                say(f"  Not offered: {d.name} ({d}). Only a USB stick with an ordinary file system counts, not an encrypted one and not one with Btrfs.")
        try:
            for i, d in enumerate(found, 1):
                say(f"  {i}  {d.name}  ({shutil.disk_usage(d).total / 1e9:.0f} GB, {d})")
            if not found:
                say(f"  There is no {'other ' if before else ''}USB stick that is open. {OPEN}" + (only_one if before else ""))
                continue
            got = answer("Its number, or nothing to look again: ")
            if not got.isdigit() or not 0 < int(got) <= len(found):
                say("  No stick was chosen.")
            elif (there := found[int(got) - 1] / FOLDER).exists():
                say(f"  {there} is there already{made_on(there)}. This program never writes over keys. Take another stick. Only if you are sure that those keys come from a run that was stopped half way\n"
                    f"  (they are worth nothing then), or if the guide tells you to, delete that folder and press Enter again. {TRASH}{or_else}")
            elif os.statvfs(there.parent).f_flag & os.ST_RDONLY:
                say(f"  {there.parent.name} can only be read. Take it out (Safely Remove), look for a small lock on its side, and plug it in again. If it stays like that, take another stick.")
            else:
                return there.parent
        except OSError as e:                                        # pulled out in between
            say(f"  A stick does not answer ({e.strerror}). Plug it in again.")


def made_on(folder: Path) -> str:
    """What the keys in FOLDER say about the run that they come from."""
    try:
        about = Stick(folder).about
    except Stop:
        return ""
    return f", made on {about.get('made', 'an unknown day')}" + (f" with the file {file_name(about['safe_file'])}" if about.get("safe_file") else "")


@nothing_typed()
def plugged_again(stick: Stick, name: str = "") -> Stick:
    """Read what is really on the stick, not what this PC remembers of it."""
    name = name or stick.name
    say(f"\nNow take the {name} out (in the file manager: Safely Remove) and plug it in again.")
    others = None                                                   # the sticks that stay in while this one is out
    end = time.monotonic() + 1800
    remind = end - 1740
    told = False
    while time.monotonic() < end:
        there = drives()                                            # before the look at what is on them, so that a stick that appears in between is not called empty
        now = next((d for d in [stick.folder.parent, *there] if is_stick(d / FOLDER, stick.id)), None)
        if now is None:
            if others is None:
                say(f"  It is out. Plug it in again. {OPEN}")
                others = {None, *map(usb_disk, there)}
            elif not told and (came := next((d for d in there if usb_disk(d) not in others), None)):
                say(f"  {came.name} ({came}) is open now, but what was just written is not on it. If that is the {name}: stop with Ctrl and C, start again, and use Safely Remove. If it happens again, take another stick.")
                told = True
        elif others is not None:
            say("  It is back.")
            stick = Stick(now / FOLDER)
            stick.name = name
            if (now / FOLDER / "update-keys.py").read_bytes() != PROGRAM:
                raise Stop(f"the program on the {name} did not come back as it was written. Take another stick")
            return stick
        elif time.monotonic() > remind:
            say(f"  The {name} is still plugged in: {now}")
            remind += 60
        time.sleep(0.5)
    raise Stop(f"the {name} did not come back with what was written on it within half an hour")


def is_stick(folder: Path, number: str) -> bool:
    try:
        return Stick(folder).id == number
    except Stop:
        return False


def give_passphrase(kind: str, name: str, papers: tuple[str, ...] = ("paper",)) -> bytes:
    new = new_passphrase()
    say(f"\nThe passphrase of the {name.replace(kind, kind.upper())}. Write it on {'paper' if len(papers) == 1 else 'TWO papers'} now, with the word \"{kind}\" and this day and time: {STARTED}. Without it the {name} is worth nothing, and nobody can help.\n"
        "Only on paper: no photo of it, and no note on a phone or online. Do not copy it with the mouse: the desktop remembers copied text, and only typing shows that the paper is right. Never put the text of this window into a chat\n"
        f"while it is there.\n\n      {new}\n")
    answer(f"Press Enter when it is on {'paper' if len(papers) == 1 else 'both papers'}. It then disappears from the screen: ")
    print("\033[2J\033[3J\033[H", end="", flush=True)
    for paper in papers:
        while as_written(typed(f"Type it from the {paper} ({name}): ")) != as_written(new):
            say(f"  That is not it. It was:   {new}   Correct the paper.")
            answer("Press Enter when the paper is right: ")
            print("\033[2J\033[3J\033[H", end="", flush=True)
    return as_written(new)


def downloads() -> Path:
    """Where the browser saves files. The desktop names that folder in the language of the account."""
    home, named = Path.home(), []
    with contextlib.suppress(OSError, ValueError):
        named = re.findall(r'^XDG_DOWNLOAD_DIR="(.+)"$', (home / ".config/user-dirs.dirs").read_text(), re.M)[-1:]
    for folder in (*(Path(re.sub(r"^\$HOME(?=/|$)", lambda _: str(home), n)) for n in named), home / "Downloads"):
        if folder.is_absolute() and folder.is_dir() and folder != home:
            return folder
    return home


def file_time() -> int:
    """The time by the clock that the kernel uses for files. Whatever is put onto this PC later was changed later, whatever other time it brings with it."""
    with tempfile.TemporaryFile() as f:
        return os.fstat(f.fileno()).st_ctime_ns


def downloaded(digest: str, since: int) -> Stick | None:
    """The safe copy, if it was downloaded after SINCE. A file that was here before may never have been anywhere else."""
    new = [f for f in downloads().glob(SAFE_FILE + "*.zip") if f.is_file() and not f.is_symlink() and f.stat().st_ctime_ns > since and not usb_disk(f)]
    for f in new:
        try:
            return safe_file(f, digest)
        except Stop as e:
            say(f"  {e}.")
    if not new:
        say(f"  There is no new file {file_name(digest)} in {downloads()}. One that was there before does not count.")
    return None


# --- make ------------------------------------------------------------------------------------------------------------------------------------------------------------------------
def developer_key() -> tuple[str, bytes, ec.EllipticCurvePrivateKey]:
    """(public half, the text for GitHub's secret, the key), made by skopeo, whose files GitHub's job reads. In a folder in memory, which is deleted."""
    with tempfile.TemporaryDirectory(dir=in_memory()) as d:
        phrase = secrets.token_urlsafe(32)
        (Path(d) / "pass").write_text(phrase + "\n")
        try:
            subprocess.run(["skopeo", "generate-sigstore-key", "--output-prefix", f"{d}/dev", "--passphrase-file", f"{d}/pass"], check=True, capture_output=True)
        except (OSError, subprocess.CalledProcessError) as e:
            raise Stop(f"skopeo could not make the key for developer builds: {getattr(e, 'stderr', b'') or e}") from None
        closed = (Path(d) / "dev.private").read_bytes()
    key = open_cosign(COSIGN.search(closed)[1], phrase.encode())
    return public_text(key), phrase.encode() + b"\n" + closed, key


def in_memory() -> Path | None:
    """A folder of this user that is never on a disk."""
    top = Path(f"/run/user/{os.getuid()}")
    return top if top.is_dir() else None


SECRETS = f"https://github.com/{GITHUB}/settings/secrets/actions"
CANNOT_SEE = "This program cannot see for sure which secrets GitHub has."
LEAVE_IT = (f"Leave {OLD_SECRET} there exactly as it is: do not open, update or delete it. PCs with 0.1.6 to 0.1.10 need it, and GitHub cannot give it back. (GitHub shows every saved\n"
            "secret as an empty box. That is as it should be.)")


def on_github() -> dict[str, str] | None:
    """The names of the secrets that GitHub has, and since when. None: gh is not here, or cannot tell."""
    try:
        p = subprocess.run(["gh", "secret", "list", "--repo", GITHUB, "--json", "name,updatedAt"], stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        return None if p.returncode else {s["name"]: s["updatedAt"] for s in json.loads(p.stdout or "[]")}
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return None


def to_github(secret: bytes) -> None:
    say(f"\nThe key for developer builds goes to GitHub, as the new secret {DEV_SECRET}. Nothing else changes there.")
    before = on_github()
    if answer("Send it now with the program gh? [Y/n] ") in ("", "y", "yes"):
        try:
            p = subprocess.run(["gh", "secret", "set", DEV_SECRET, "--repo", GITHUB], input=secret, capture_output=True, timeout=60)
            if p.returncode == 0:
                return say("  GitHub has it.")
            say(f"  gh could not do it: {p.stderr.decode(errors='replace').strip()[:300]}")
        except subprocess.TimeoutExpired:
            say("  gh gives no answer.")
        except OSError as e:
            say(f"  gh is not here ({e}).")
    with tempfile.NamedTemporaryFile(dir=in_memory(), prefix="developer-key-for-github-", suffix=".txt") as f:                       # it goes away with the next line, or with the program
        f.write(secret)
        f.flush()
        say(f"  By hand:\n  1. Open this file in a text editor, not in this window, and never put its text into a chat. It is an open key:\n     {f.name}\n"
            f"  2. Open {SECRETS}/new , name it {DEV_SECRET} (with DEV in the middle), and paste the whole text of the file, from its\n"
            f"     first line (letters and digits at random) to its last (END ...). If the list there has that name already, use the pencil in its line.\n     {LEAVE_IT}\n"
            "  3. Clear the clipboard, which remembers the text: its symbol is next to the clock.")
        while True:
            answer("Press Enter when GitHub has it. The file is then deleted: ")
            now = on_github()
            if now is None or before is None and DEV_SECRET in now:
                if yes(f"  {CANNOT_SEE} Look at the page: does the list there have {DEV_SECRET}, updated just now? Type yes or no: "):
                    return None
            elif DEV_SECRET in now and now[DEV_SECRET] != (before or {}).get(DEV_SECRET):
                return None
            else:
                say(f"  GitHub does not have it yet: gh finds {'the one from ' + now[DEV_SECRET] if DEV_SECRET in now else 'no secret with that name'}.")


def make(a) -> None:
    say(f"This makes the new keys for TGOS's updates, on {'one USB stick and in one closed file' if a.one_stick else 'two USB sticks'}. It takes about ten minutes.\n"
        + ("You need a USB stick, three papers, a pen, and a cloud drive of yours that you open in the browser.\n" if a.one_stick else "You need two USB sticks, paper and a pen. With one stick, stop here with Ctrl and C, and start with make --one-stick.\n")
        + f"The first keys are not needed for it, and nothing is deleted. GitHub keeps its key {OLD_SECRET} and goes on signing with it, so PCs with TGOS notice nothing.")
    ask("\nReady?", "yes")
    with only_one(output_folder(a.out)) as folder:
        new_keys(a, folder / PUBLIC_HALVES)


@contextlib.contextmanager
def only_one(folder: Path):
    """A second `make` in another window would take the first one's file away."""
    lock = os.open(folder, os.O_RDONLY)
    try:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop("another `make` is running, in another window. Go on there, or end that one first with Ctrl and C") from None
        except OSError:                                             # a file system without locks
            pass
        yield folder
    finally:
        os.close(lock)


def new_keys(a, out: Path) -> None:
    began = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())      # as GitHub writes it
    if out.exists():
        raise Stop(f"{out} is there already, from another `make`. Its two copies have the keys that count. Only if no version and no developer build with them is out, and they are gone or not good:\n"
                   "delete that file first")
    unready = out.with_name("update-keys-not-finished.json")
    write(unready, b"")                                             # a folder that cannot be written is found out now, not after GitHub has the new key
    unready.unlink()
    before = first_time()
    keys = {name: ec.generate_private_key(ec.SECP256R1()) for name in SAFE}
    public = {n: public_text(k) for n, k in keys.items()}
    public["developer"], secret, dev_key = developer_key()
    say("\n1 of 4: the passphrases, one for each copy")
    made: list[Stick] = []
    used: list[str] = []
    try:
        phrases = {"safe": give_passphrase("safe", "safe copy", ("first paper", "second paper")) if a.one_stick else give_passphrase("safe", "safe stick"), "working": give_passphrase("working", "working stick")}
        two_copies(keys, public, phrases, made, used, a.one_stick)
        say("\n4 of 4: GitHub, and the public halves")
        halves = (json.dumps({"made": time.strftime("%Y-%m-%d"), "public": public, "proofs": {n: sign(k, (PROOF % public[n]).encode()) for n, k in (keys | {"developer": dev_key}).items()}}, indent=1) + "\n").encode()
        write(unready, halves)
        to_github(secret)
        os.replace(unready, out)                                    # last: whoever finds a file with this name may count on the key that GitHub has
    except BaseException:
        for file in (out, unready):
            file.unlink(missing_ok=True)
        places = [f"the folder {FOLDER} on the {x.name}" for x in made] + ([f"the file {file_name(made[0].about['safe_file'])}, if it is in your cloud drive or in {downloads()} already"] if a.one_stick and made else [])
        say("\nThis run did not get to its end, so its new keys are worth nothing. " + (f"Delete {' and '.join(places)}. {TRASH} " if made else "") +
            f"Tear up every paper with {STARTED} on it, only those, and start again. PCs with TGOS and GitHub's key for them are as they were.")
        raise
    with contextlib.suppress(OSError, KeyboardInterrupt):           # everything is done, and what is in the file is on the disk since before. So Ctrl and C ends nothing but the wait
        on_disk(out.parent)
    for stick in made:                                              # the sign that this run got to its end, and a second copy of the proofs, which cannot be made again
        with contextlib.suppress(OSError, KeyboardInterrupt):
            write(stick.folder / PUBLIC_HALVES, halves)
    say(f"  The public halves, with a proof for each key, are in\n  {out}\n  They are not secret. The project puts them into the next version (tools/new-update-keys.py).\n\n"
        + (f"Done. Take the stick out. From now on:\n"
           f"  - {STICK_RULES}\n"
           f"  - Three papers count, those with {STARTED}. Keep all of them, and tear up papers of other runs only now.\n"
           f"  - The file {file_name(made[0].about['safe_file'])} has to stay in the cloud drive. Do not delete it. The one that came back to {downloads()} can\n"
           "    go into a second cloud drive (one closed account is then no loss). Then delete it here.\n"
           "  - One paper \"safe\" goes into another house, with what gets you into that cloud drive after a fire, without this PC and without your phone (at Google the backup codes, at Apple a\n"
           "    recovery key or a recovery contact). The other one stays here, for the check once a year.\n" if a.one_stick else
           f"Done. Take both sticks out, and put the safe one and its paper in two other places. The papers that count are those with {STARTED}.\n{STICK_RULES}\n") +
        f"The secret {OLD_SECRET} stays on GitHub. Never delete or replace it, and never delete the repository: PCs with 0.1.6 to 0.1.10 get their updates through it, and GitHub cannot give it back.")
    try:
        now = on_github()
    except KeyboardInterrupt:                                       # the keys are made, and this only ends the look
        now = None
    if now is None:
        say(f"\nOne last look: this program asked GitHub again, and got no answer. Open the list on {SECRETS} , and only look: {OLD_SECRET} must be in it, and not updated today.\n"
            f"If it is gone or was updated, do not try to put it back. Keep every copy and every paper. What to do then: {GUIDE}.")
    elif OLD_SECRET not in now or (now[OLD_SECRET] != before[OLD_SECRET] if before else now[OLD_SECRET] >= began):                 # by hand, on the page for secrets. The new keys are good, so they are kept
        say(f"\nSTOP HERE: {OLD_SECRET} on GitHub is {'another one' if OLD_SECRET in now else 'gone'} since this run began. Change nothing on GitHub, and do not try to put it back. The new keys are good:\n"
            f"keep every copy and every paper. What to do now: {GUIDE}.")


def first_time() -> dict[str, str] | None:
    """What GitHub has before anything is made. A second `make` would put another developer key there than the one that the project has, or that the first one's sticks belong to."""
    try:
        with urllib.request.urlopen(f"{RAW}/dev/release/update-keys.json", timeout=60):
            raise Stop("the project has the keys of an earlier `make` already. This one would replace the key for developer builds on GitHub, and nothing could sign them anymore.\n"
                       "For a new stick:   python3 -I update-keys.py copy --keys COPY   (docs/update-keys.md, \"A new stick from a copy that is left\").\n"
                       f"Only if no version AND no developer build with those keys is out, new ones harm nobody. How to start again then: {GUIDE}")
    except OSError as e:
        if getattr(e, "code", None) != 404:
            raise Stop(f"GitHub does not say whether the project has new keys already ({e}). Nothing was made. Look at this PC's network, and try again later") from None
    if (have := on_github()) is None:
        say(f"\n{CANNOT_SEE} Open the list on {SECRETS} , and only look. {LEAVE_IT}")
        there = yes(f"Do you see the name {OLD_SECRET} in the list? Type yes or no: ")
    else:
        there = OLD_SECRET in have
    if not there:
        raise Stop(f"GitHub does not have the secret {OLD_SECRET}. PCs with 0.1.6 to 0.1.10 get their updates through its signature, so a version with new keys would not reach them.\n"
                   f"Nothing was made. Change nothing on GitHub, and do not add that secret yourself. What to do now: {GUIDE}")
    if have is None or DEV_SECRET in have:
        say("\nA look at the newest developer build: do PCs trust the keys of an earlier `make` already? This can take some minutes ...")
        with nothing_typed():
            if in_a_developer_build():
                raise Stop(f"the newest developer build has a key for developer builds, so PCs trust the keys of an earlier `make` already. New keys would cut those PCs off from all later builds.\n"
                           f"Nothing was made. Leave {DEV_SECRET} on GitHub as it is: it signs for those PCs. What to do now: {GUIDE}")
    if have is None:
        say(f"\nIf {DEV_SECRET} is in the list, too, a `make` came this far before. If that one got to its end, its stick and papers are the good ones: then stop here with Ctrl and C.")
        ask(f"Is {DEV_SECRET} not in the list, or from a `make` that was stopped?", "yes")
    elif DEV_SECRET in have:
        say(f"\nGitHub has a key for developer builds from {have[DEV_SECRET]}, so a `make` came this far before. If it got to its end, its stick and papers are the good ones: then stop here, and look for\n"
            f"the file {PUBLIC_HALVES} that it wrote. It is on the stick, too. If that run was stopped at its last step, or if the file is nowhere anymore, go on: this run replaces that key.")
        ask(f"\nReplace {DEV_SECRET}, the one with DEV in the middle?", "replace")
    return have


def in_a_developer_build() -> bool:
    """Has a developer build with a key of its own been published? The newest one tells: nothing goes back behind it."""
    try:
        registry = Registry(f"{IMAGES[0]}-dev")
        return PKI + "tgos-dev.pub" in rule_in(registry, json.loads(registry.read("manifests", registry.digest("latest"))))
    except (OSError, ValueError, KeyError, EOFError, tarfile.TarError, http.client.HTTPException) as e:
        raise Stop(f"the newest developer build cannot be read ({type(e).__name__}: {e}). Nothing was made. Look at this PC's network, and try again later") from None


def two_copies(keys: dict[str, ec.EllipticCurvePrivateKey], public: dict[str, str], phrases: dict[str, bytes], made: list[Stick], used: list[str], one_stick: bool) -> None:
    safe, working = ("safe", "the SAFE stick, which will stay in another place"), ("working", "the WORKING stick, for the releases")
    data = in_one_file(closed("safe", keys, public, phrases["safe"], None, as_file=True)) if one_stick else b""
    digest = hashlib.sha256(data).hexdigest() if one_stick else None
    for step, (kind, what) in enumerate([working] if one_stick else [safe, working], 2):
        say(f"\n{step} of 4: the {kind} stick")
        top = choose_stick(what, made, used, f" The two copies must be on two different sticks. If you have only one: stop with Ctrl and C, delete the folder {FOLDER} on it, and start again with --one-stick.")
        made.append(write_stick(top, kind, keys, public, phrases[kind], digest))
        used.append(usb_disk(top))
        stick = made[-1] = plugged_again(made[-1])
        used.append(usb_disk(stick.folder))
        ask_passphrase(stick, phrases[kind])
        say(f"  The {kind} stick is good: every key on it was read back, opened with the paper's passphrase, and has signed.")
    if one_stick:
        say("\n3 of 4: the safe copy, as one file")
        safe_copy_elsewhere(data, digest, phrases["safe"])
        seen(made[0])


def in_one_file(files: dict[str, bytes]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        for name, text in files.items():
            z.writestr(f"{FOLDER}/{name}", text)
    return data.getvalue()


def safe_copy_elsewhere(data: bytes, digest: str, passphrase: bytes) -> None:
    """The file has to come back from the place where it will stay, as a stick has to be plugged in again. This program cannot see where it was, only that it was gone from here."""
    file = downloads() / file_name(digest)
    while True:
        try:
            write(file, data)
            say(f"\nIt is this file:\n\n      {file}\n\nUpload it in the browser to a cloud drive of yours. Not to GitHub, and not onto the stick or into a folder of this PC: one fire or one thief would then have both copies.\n"
                "The phone is not enough either, for the same reason. Every key in the file is closed with the passphrase on the two papers \"safe\". Never keep that passphrase in the cloud drive.\n")
            answer("Press Enter when the upload is complete. This PC then deletes its own copy: ")
        finally:
            file.unlink(missing_ok=True)
        since = file_time()
        say(f"\nNow download it from there again, into {file.parent}. {PRIVATELY} Only what comes back counts.")
        while answer("Press Enter when it is downloaded. (Or type new, if the upload did not work: you then get the file once more.) ") != "new":
            if back := downloaded(digest, since):
                ask_passphrase(back, passphrase)
                return say("  The safe copy is good: it came back exactly as it was, every key in it was opened with the paper's passphrase, and has signed.")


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

    def digest(self, tag: str) -> str:
        with self.open("manifests", tag) as r:
            return "sha256:" + hashlib.sha256(r.read(1 << 24)).hexdigest()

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
            with gzip.open(f) as g:
                with tarfile.open(fileobj=g, mode="r|") as t:
                    for m in t:
                        path = posixpath.normpath("/" + m.name).lstrip("/")
                        if wanted.fullmatch(path):
                            found[path] = t.extractfile(m).read(1 << 20) if m.isreg() else b"not a file"
                g.seek(t.offset)                                    # tarfile ends quietly at a header that it cannot read, and another program may read on
                while chunk := g.read(1 << 20):
                    if chunk.strip(b"\0"):
                        raise Stop(f"{self.repo}@{digest}: a layer has something behind its end that this program cannot read")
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
    """The rule for updates and the key files that an image with the keys PUBLIC must have (data/update-source.json, image/build/update-source.py). Up to 0.1.10 there is no "developer"."""
    rule = lambda *names: [{"type": "sigstoreSigned", "keyPaths": [f"/{PKI}{n}" for n in names], "signedIdentity": {"type": "matchRepository"}}]
    main, spare, dev = "tgos-updates.pub", "tgos-updates-backup.pub", "tgos-dev.pub"
    rules, keys = {NAMESPACE: rule(main, spare)}, {PKI + main: pem(public["main"]), PKI + spare: pem(public["spare"])}
    if "developer" in public:
        rules |= {f"{NAMESPACE}/{n}-dev": rule(dev, main, spare) for n in IMAGES}
        keys[PKI + dev] = pem(public["developer"])
    return rules, keys


def as_recorded(public: dict[str, str]) -> list[str]:
    """The two keys for tested versions as release/tested-images.json has them."""
    return [base64.b64encode(pem(public[n])).decode() for n in ("main", "spare")]


def ships(tested: dict, version: str, stick: Stick) -> dict[str, str]:
    """The public halves that VERSION must ship: this stick's. A repair of 0.1.10 that comes before the change of keys still has the first ones, and no stick can sign that."""
    if not any(e["keys"] != as_recorded({"main": FIRST["first-main"], "spare": FIRST["first-spare"]}) for v, e in tested.items() if number(v) <= number(version)):
        raise Stop(f"{version} still ships the first keys, like 0.1.10. GitHub's job signs such a version by itself, and its PCs would refuse this stick's signature. There is nothing to do by hand")
    return stick.public


def check_rule(files: dict[str, bytes], public: dict[str, str]) -> None:
    """Stop unless the image makes PCs trust exactly the keys PUBLIC: with a foreign key in it, a signature would hand every PC to its owner, for good."""
    rules, keys = expected_rules(public)
    policy = json.loads(files["etc/containers/policy.json"])
    ours = {s: r for s, r in policy["transports"]["docker"].items() if s.startswith(NAMESPACE)}
    if policy.get("default") != [{"type": "reject"}] or ours != rules or json.loads(files["usr/share/tgos/update-rules.json"]) != rules:
        raise Stop("the image's rule for updates is not the one that belongs to the keys that it should have")
    for path, data in keys.items():
        if files.get(path) != data:
            raise Stop(f"the image has another key in /{path} than it should. Do NOT sign it: PCs would trust that key from then on")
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


def published(ref: str, version: str) -> dict[str, str]:
    """The digests in the signatures of VERSION that the project has at REF, a tag or a branch."""
    url = f"{RAW}/{ref}/release/signatures/{version}.json"
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return {name: image["digest"] for name, image in json.loads(r.read(1 << 24))["images"].items()}
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {}
        raise Stop(f"{url}: {e}") from None
    except (KeyError, TypeError, AttributeError, ValueError):
        raise Stop(f"{url} cannot be read as a file with signatures. Find out what it is before you sign") from None


def signed_text(name: str, version: str, digest: str) -> bytes:
    """What a signature is made for: this digest, under this name. PCs compare the name's repository and the digest."""
    return json.dumps({"critical": {"identity": {"docker-reference": f"{NAMESPACE}/{name}:{version}"}, "image": {"docker-manifest-digest": digest},
                                    "type": "cosign container image signature"}, "optional": {"creator": "tools/update-keys.py"}}).encode()


def sign_version(a) -> None:
    if not re.fullmatch(r"\d+\.\d+\.\d+", a.version):
        raise Stop(f"{a.version!r} is not a version like 0.9.0")
    stick = Stick(Path(a.keys)) if a.keys else stick_at(None)
    say(f"Version {a.version}, with the keys of the {stick.kind} stick.")
    tested = json.loads(Path(a.tested).read_bytes() if a.tested else fetch(f"{RAW}/v{a.version}/release/tested-images.json"))
    if a.version not in tested:
        raise Stop(f"{a.version} is not in the list of tested images: it has not passed its release test")
    digests = {n: tested[a.version][n] for n in IMAGES}
    for name, told in zip(IMAGES, a.digest):
        if not re.fullmatch(r"(sha256:)?[0-9a-f]{64}", told):
            raise Stop(f"{told} is not a whole digest. It has 64 letters and digits; a part of one can be forged")
        if digests[name] != "sha256:" + told.removeprefix("sha256:"):
            raise Stop(f"GitHub says that the tested {name} {a.version} is\n  {digests[name]}\nand you were told\n  {told}\nDo NOT sign: you took the wrong line, or somebody has changed it")
    log = stick.folder / "signed.json"
    try:
        signed = json.loads(log.read_text()) if log.exists() else {}
    except ValueError:
        raise Stop(f"{log}, the list of what this stick has signed, cannot be read. Look at it, and delete it if it is empty or damaged") from None
    if signed.get(a.version, digests) != digests:
        raise Stop(f"this stick has signed OTHER images as {a.version} before. A published version never changes: something is wrong, do not sign")
    for ref in (f"v{a.version}", "dev", "main"):                     # a stick that `copy` has made knows nothing of the earlier signatures
        for name, there in published(ref, a.version).items():
            if there != digests.get(name):
                raise Stop(f"the project has a signature for ANOTHER {name} {a.version} already ({ref}: {there}). A published version never changes: something is wrong, do not sign")
    names = a.use or ["main"]
    if missing := [n for n in names if n not in (SAFE if stick.kind == "safe" else WORK)]:
        raise Stop(f"this stick has no key {', '.join(missing)}")
    public = ships(tested, a.version, stick)
    signers = [stick.public[n] for n in names]
    alone, behind = left_behind(tested, a.version, signers), left_behind(tested, a.version, [*signers, FIRST["first-main"]])       # whom this stick does not reach, and whom GitHub's key does not reach either
    if a.version in alone:
        raise Stop(f"{a.version} ships other keys than {' and '.join(names)}, so its own PCs would refuse this signature")
    if (told := sorted(a.leave_behind or [], key=number)) not in (behind, alone):
        raise Stop(f"PCs with {', '.join(behind) or 'no version'} would refuse this signature and get no update anymore. If that is meant: --leave-behind {' '.join(behind)}" if behind
                   else "--leave-behind names versions that this signature does reach. " + (f"GitHub's key alone reaches {', '.join(alone)}: name exactly those, and only if GitHub has lost it" if alone else ""))
    behind, along = told, [v for v in alone if v not in told]
    with nothing_typed():
        for name, digest in digests.items():
            say(f"  reading {name} as GitHub built it ...")
            registry = Registry(name)
            manifest = json.loads(registry.read("manifests", digest))
            label = json.loads(registry.read("blobs", manifest["config"]["digest"]))["config"]["Labels"].get("io.tgos.version")
            if label != a.version:
                raise Stop(f"{name}@{digest} says that it is version {label}")
            check_rule(rule_in(registry, manifest), public)
            say(f"    it is {name} {a.version}, it is the one that you were told, and PCs will trust exactly the right keys with it\n    {digest}")
    keys = ask_passphrase(stick)
    doc = {"version": a.version, "leaves_behind": behind, "github_signs_for": along, "images": {}}
    for name, digest in digests.items():
        text = signed_text(name, a.version, digest)
        made = [{"key": n, "payload": base64.b64encode(text).decode(), "signature": sign(keys[n], text)} for n in names]
        if not all(good(stick.public[n], text, s["signature"]) for n, s in zip(names, made)):
            raise Stop("a signature that was just made is not good")
        doc["images"][name] = {"digest": digest, "signatures": made}
    out = output_folder(a.out)
    out = out / "signatures" if (out / "tested-images.json").is_file() else out
    out.mkdir(exist_ok=True)
    write(log, (json.dumps(signed | {a.version: digests}, indent=1) + "\n").encode())          # first: a version is never signed without a note on the stick
    write(out / f"{a.version}.json", (json.dumps(doc, indent=1) + "\n").encode())
    say(f"\nSigned. The file {out / (a.version + '.json')} holds nothing secret; the project adds it, and GitHub publishes {a.version} with it.\n"
        + (f"PCs with {', '.join(along)} do not know this stick's keys. For them GitHub's job signs along with {OLD_SECRET}, and it stops if that secret is not there.\n" if along else "")
        + (last_seen(stick) if stick.about.get("safe_file") is not None else TAKE_OUT))


# --- check and copy --------------------------------------------------------------------------------------------------------------------------------------------------------------
def tried(stick: Stick) -> None:
    names = ask_passphrase(stick)
    say(f"The {stick.name} can be read. Each of its keys opens and signs: {', '.join(names)}.")


def check(a) -> None:
    tried(stick := stick_at(a.keys))
    compare(stick)
    if stick.name == "safe copy" or (digest := stick.about.get("safe_file")) is None:
        return
    since = file_time()
    say(f"\nNow the safe copy, {file_name(digest)}. Download it from your cloud drive now, into {downloads()}. {PRIVATELY}\n"
        "Leave your phone aside for once: after a fire you have to get in without it. If you cannot, use it, and get backup codes for that account today.")
    while answer("Press Enter when it is downloaded, or type skip: ") != "skip":
        if file := downloaded(digest, since):
            if file.public != stick.public:                         # a stick that `copy` has made from the file does not know the file byte for byte
                raise Stop("this file has other keys than this stick: it comes from another `make`. Delete nothing. Look whether the cloud drive has a file TGOS-safe-copy with another name")
            tried(file)                                             # its keys are the stick's, which were compared above
            return seen(stick)
    say("The safe copy that is a file was NOT checked. If it is gone from the cloud drive, this stick is the only copy: look whether this PC still has a download of the file and upload that again,\n"
        f"and make a second stick today:\n\n  {command(stick, 'copy --keys ' + shlex.quote(str(stick.folder)))}")


def copy(a) -> None:
    source = stick_at(a.keys)
    keys, kind = ask_passphrase(source), source.kind
    try:
        compare(source)
    except Stop as e:                                               # whoever changes the project must not be able to keep the last copy from being doubled
        say(f"\n{e}.")
        ask("\nA copy of these keys does no harm. Make it?", "yes")
    if kind == "safe":
        say("\nWhat is the new stick for?\n"
            "  working   for the releases, because that stick is lost or broken. It gets the main keys only, and a new passphrase.\n"
            "  safe      a second safe copy, for another place. It gets every key, and has the passphrase of the safe copy.\n"
            "            Take this too when the working stick AND its paper may be in other hands: only this one has the spare key.")
        while (kind := answer("Type working or safe: ")) not in ("working", "safe"):
            pass
    disk = usb_disk(source.folder) if source.name != "safe copy" else None
    new = None
    try:
        phrase = give_passphrase("working", "working stick") if kind != source.kind else source.passphrase
        top = choose_stick(f"the NEW {kind} stick", [source] if disk else [], [disk] if disk else [], or_else="" if disk else
                           "\n  Or if this is the stick whose paper is lost: the copy that you have just opened is good, and the new stick is made from it. Then delete that folder, too.")
        new = write_stick(top, kind, keys, source.public, phrase, source.about.get("safe_file"), in_use=True)
        ask_passphrase(plugged_again(new, f"NEW {kind} stick ({top.name})"), phrase)
    except BaseException:                                           # the good stick can be the last copy, so no sentence may be read as "delete that one"
        say("\nThe new stick is not finished. " + (f"Delete the folder {FOLDER} on the NEW stick ({top.name}). {TRASH} " if new else "") + (f'Tear up only the NEW paper "{kind}", with {STARTED}. ' if kind != source.kind else "") +
            f'The copy that it was made from is good, and so is its paper "{source.kind}": keep both. Then start again.' +
            (f"\nIf you are not sure which stick is the NEW one, delete nothing yet: take both out, plug one in, right-click in its folder {FOLDER}, choose \"Open Terminal Here\", and run   python3 -I update-keys.py check   there. The good one says\n"
             f"\"The {source.kind} stick can be read. Each of its keys opens and signs\"." if disk else ""))
        raise
    with contextlib.suppress(OSError, ValueError):                  # not in a safe copy that is a file
        write(new.folder / PUBLIC_HALVES, (source.folder / PUBLIC_HALVES).read_bytes())
    say(f"The new {kind} stick is good. The copy that it was made from is as it was."
        + ("\nTear up the paper \"working\" with the earlier day and time: with it, the lost stick could still be opened." if kind != source.kind else "\nIt has no spare, because the copy that it was made from has none." if kind == "working" else "")
        + (f"\n{STICK_RULES}" if kind == "working" else "\nIt belongs in another place than the working stick and than its paper \"safe\"."))


def compare(stick: Stick) -> None:
    """Are these the keys that the project has? A `make` that was stopped leaves a stick with good keys that no PC will ever know."""
    try:
        with urllib.request.urlopen(f"{RAW}/dev/release/update-keys.json", timeout=60) as r:
            public = json.load(r)["public"]
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as e:
        why = f"NOT compared with the project's keys ({type(e).__name__}: {e}). "
        if getattr(e, "code", None) != 404:                         # no network, or an answer that is none, says nothing about these keys
            return say(f"{why}Try it again later.")
        done = (stick.folder / PUBLIC_HALVES).exists()
        return say(f"{why}Before the project has them, that is as it should be.\n"
                   + (f"The `make` that these keys come from got to its end. The file that the project needs from it is {stick.folder / PUBLIC_HALVES}." if done else
                      "This copy does not say whether the `make` that its keys come from got to its end. (A safe copy in a file never does, nor does a stick that was made from one.) If that run never said Done,\n"
                      "its keys are worth nothing: then start again."))
    if public != stick.public:                                      # whoever has the GitHub login can cause this. So never call the stick worthless
        raise Stop("the project has OTHER keys than this stick. Delete nothing and throw nothing away. Either this stick comes from a `make` that was stopped, or from before a change of keys, or somebody\n"
                   "has changed the project. Find out which first")
    say("They are the keys that the project has.")


SIGNALS = (signal.SIGINT, signal.SIGQUIT, signal.SIGHUP, signal.SIGTERM)


def end_like_ctrl_c() -> None:
    """A window that is closed, or a PC that shuts down, ends this program as Ctrl and C do: what it has open is deleted. A second one of them does not stop that."""
    def ended(number, frame):
        no_more_signals()
        raise KeyboardInterrupt
    for s in SIGNALS:
        signal.signal(s, ended)


def no_more_signals() -> None:
    """From here on the program only tidies up and ends."""
    for s in SIGNALS:
        signal.signal(s, signal.SIG_IGN)


def no_core_dump() -> None:
    """A crash, or Ctrl and \\, must not write the open keys to this PC's disk."""
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    ctypes.CDLL(None).prctl(4, 0, 0, 0, 0)                          # PR_SET_DUMPABLE: a limit of 0 does not stop a dump into a program, which is what systemd uses


def little_memory() -> None:
    """A key file from outside names the work that opening it takes. One that somebody has changed must not take all memory of this PC."""
    resource.setrlimit(resource.RLIMIT_AS, (1 << 30, resource.getrlimit(resource.RLIMIT_AS)[1]))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    m = sub.add_parser("make")
    m.add_argument("--out", help="the folder for the file with the public halves")
    m.add_argument("--one-stick", action="store_true", help="the safe copy is a closed file, for a cloud drive")
    s = sub.add_parser("sign")
    s.add_argument("version")
    s.add_argument("digest", nargs=2, help="the whole digest of tgos and of tgos-nvidia, from the PC that ran the release test")
    s.add_argument("--with", dest="use", action="append", choices=SAFE, metavar="KEY", help=f"sign with these keys instead of main: {', '.join(SAFE)}")
    s.add_argument("--leave-behind", nargs="+", metavar="VERSION", help="PCs with exactly these versions will get no update anymore")
    s.add_argument("--tested", help="release/tested-images.json from here, not from the version's tag on GitHub")
    s.add_argument("--out", help="the folder for VERSION.json")
    for p in (s, sub.add_parser("check"), c := sub.add_parser("copy")):
        p.add_argument("--keys", required=p is c, help=f"the folder {FOLDER} of the stick (as a rule the one this program is in), or the file {SAFE_FILE}-XXXXXX.zip for check and copy")
    a = ap.parse_args(argv)
    no_core_dump()
    end_like_ctrl_c()
    if a.do in ("check", "copy"):
        little_memory()
    try:
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise Stop("these keys are used only by a person at a terminal (CONTRIBUTING.md, rule 6)")
        {"make": make, "sign": sign_version, "check": check, "copy": copy}[a.do](a)
        return 0
    except Stop as e:
        why = f"{e}"
    except (OSError, ValueError, http.client.HTTPException) as e:   # no network, a full or read-only disk, an answer that is not JSON
        why = f"{type(e).__name__}: {e}"
    except (KeyboardInterrupt, EOFError):
        why = "stopped by you"
    with contextlib.suppress(OSError):                              # the window may be gone
        say(f"\nSTOP: {why}.")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
