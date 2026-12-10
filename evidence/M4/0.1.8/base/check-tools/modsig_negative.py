#!/usr/bin/env python3
"""Negative controls for modsig.py's verification: the same openssl command must REFUSE a wrong certificate and a changed module.
usage: modsig_negative.py MODULE_INTREE MODULE_UB BUILDKEY_NEW.pem BUILDKEY_OLD.pem UB.pem"""
import lzma
import struct
import subprocess
import sys
import tempfile

MAGIC = b"~Module signature appended~\n"


def split(path):
    data = open(path, "rb").read()
    data = lzma.decompress(data) if path.endswith(".xz") else data
    assert data.endswith(MAGIC)
    ms = data[-len(MAGIC) - 12:-len(MAGIC)]
    sig_len = struct.unpack(">I", ms[8:12])[0]
    end = len(data) - len(MAGIC) - 12
    return data[:end - sig_len], data[end - sig_len:end]


def verify(body, p7, cert):
    with tempfile.NamedTemporaryFile(dir="/dev/shm") as fs, tempfile.NamedTemporaryFile(dir="/dev/shm") as fb:
        fs.write(p7); fs.flush(); fb.write(body); fb.flush()
        r = subprocess.run(["openssl", "cms", "-verify", "-binary", "-inform", "DER", "-in", fs.name, "-content", fb.name, "-certfile",
                            cert, "-nointern", "-noverify", "-out", "/dev/null"], capture_output=True, text=True)
    last = (r.stderr.strip().splitlines() or [""])[-1]
    return f"exit status {r.returncode}: {last[:110]}"


intree, ub_mod, bk_new, bk_old, ub = sys.argv[1:6]
b1, s1 = split(intree)
b2, s2 = split(ub_mod)
flip = bytearray(b1); flip[len(flip) // 2] ^= 1
flip2 = bytearray(b2); flip2[len(flip2) // 2] ^= 1
for label, args, want in (
        ("in-tree module, its own build key (control)", (b1, s1, bk_new), 0),
        ("in-tree module, the OLD kernel's build key", (b1, s1, bk_old), 1),
        ("in-tree module, Universal Blue's certificate", (b1, s1, ub), 1),
        ("in-tree module with one bit changed, its own build key", (bytes(flip), s1, bk_new), 1),
        ("Universal Blue module, Universal Blue's certificate (control)", (b2, s2, ub), 0),
        ("Universal Blue module, the new build key", (b2, s2, bk_new), 1),
        ("Universal Blue module with one bit changed", (bytes(flip2), s2, ub), 1)):
    got = verify(*args)
    ok = got.startswith("exit status 0") == (want == 0)
    print(f"{'+++ as expected' if ok else '!!! NOT AS EXPECTED'}: {label}: {got}")
