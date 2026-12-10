"""tools/set-up-this-pc.sh, step 4: Claude Code is installed only from a release whose list of checksums is signed by the pinned key
(review SEC-5 and FX-06, E-061). Throwaway keys stand in for Anthropic's: the check must accept the pinned key's signature and refuse
everything else, also when the downloaded key file carries the pinned key next to another one."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SETUP = Path(__file__).resolve().parents[1] / "tools" / "set-up-this-pc.sh"
pytestmark = pytest.mark.skipif(sys.platform == "win32" or not shutil.which("gpg") or not shutil.which("bash"), reason="needs bash and gpg")
MANIFEST = '{"version": "9.9.9", "platforms": {"linux-x64": {"checksum": "%s", "size": 3}}}' % ("ab" * 32)


def gpg(home, *args):
    return subprocess.run(["gpg", "--batch", "--homedir", str(home), *args], capture_output=True, text=True, check=True).stdout


@pytest.fixture(scope="module")
def keys(tmp_path_factory):
    d = tmp_path_factory.mktemp("gpg")
    out = {}
    for name in ("release", "other"):
        home = d / name
        home.mkdir(mode=0o700)
        gpg(home, "--pinentry-mode", "loopback", "--passphrase", "", "--quick-gen-key", f"{name} <{name}@example.invalid>", "ed25519", "sign", "1d")
        fpr = next(line.split(":")[9] for line in gpg(home, "--with-colons", "--fingerprint").splitlines() if line.startswith("fpr:"))
        (d / f"{name}.asc").write_text(gpg(home, "--armor", "--export"))
        out[name] = (home, fpr, d / f"{name}.asc")
    yield out
    for home, _, _ in out.values():
        subprocess.run(["gpgconf", "--homedir", str(home), "--kill", "all"], capture_output=True)


def release(tmp_path, keys, signer="release", text=MANIFEST):
    m = tmp_path / "manifest.json"
    m.write_text(text)
    home = keys[signer][0]
    gpg(home, "--yes", "--output", str(tmp_path / "manifest.json.sig"), "--detach-sign", str(m))
    return m, tmp_path / "manifest.json.sig"


def signed(keyfile, manifest, sig, fpr):
    r = subprocess.run(["bash", "-c", 'TGOS_SETUP_LIB=1 source "$0"; claude_manifest_signed "$@"', str(SETUP), str(keyfile), str(manifest), str(sig), fpr],
                       capture_output=True, text=True)
    return r.returncode, r.stdout


def test_the_pinned_key_is_accepted(tmp_path, keys):
    m, s = release(tmp_path, keys)
    rc, out = signed(keys["release"][2], m, s, keys["release"][1])
    assert rc == 0 and "VALIDSIG" in out


def test_another_key_is_refused_even_next_to_the_pinned_one(tmp_path, keys):
    m, s = release(tmp_path, keys, signer="other")
    both = tmp_path / "both.asc"
    both.write_text(keys["release"][2].read_text() + keys["other"][2].read_text())
    assert signed(keys["other"][2], m, s, keys["release"][1])[0] != 0
    rc, out = signed(both, m, s, keys["release"][1])
    assert rc != 0 and "VALIDSIG" in out  # a good signature, but not by the pinned key


def test_a_changed_or_unsigned_list_is_refused(tmp_path, keys):
    m, s = release(tmp_path, keys)
    m.write_text(MANIFEST.replace("ab", "cd", 1))
    rc, out = signed(keys["release"][2], m, s, keys["release"][1])
    assert rc != 0 and "BADSIG" in out
    s.write_text("not a signature")
    assert signed(keys["release"][2], m, s, keys["release"][1])[0] != 0
    assert signed(keys["release"][2], m, tmp_path / "missing.sig", keys["release"][1])[0] != 0


def test_a_malformed_pin_is_refused(tmp_path, keys):
    m, s = release(tmp_path, keys)
    for pin in ("", keys["release"][1].lower(), ".*", keys["release"][1][:-1]):
        assert signed(keys["release"][2], m, s, pin)[0] != 0, pin


def test_the_checksum_comes_only_from_a_well_formed_entry(tmp_path):
    def checksum(text, platform="linux-x64"):
        (tmp_path / "m.json").write_text(text)
        return subprocess.run(["bash", "-c", 'TGOS_SETUP_LIB=1 source "$0"; claude_checksum "$@"', str(SETUP), str(tmp_path / "m.json"), platform],
                              capture_output=True, text=True).stdout.strip()
    assert checksum(MANIFEST) == "ab" * 32
    assert checksum(MANIFEST, "linux-arm64") == ""
    assert checksum(MANIFEST.replace("ab" * 32, "ab" * 31 + "zz")) == ""
    assert checksum("not json") == ""
