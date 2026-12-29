"""The help page's steps for a forgotten login password (IN-32) add `rescue` to the kernel's line. Root is locked, so the rescue shell opens only because a program of the base acts
on that word. The image build stops when a later base no longer does. The check is run here as image/build/build.sh writes it, on made-up copies of that program."""
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
GENERATOR = "/usr/lib/systemd/system-generators/coreos-sulogin-force-generator"
# The lines of the base's generator that the check is about, as the pinned Bazzite base has them
BASE = """#!/usr/bin/bash
write_dropin() {
    cat > "${out_dir}/sulogin-force.conf" <<EOF
# Automatically created by coreos-sulogin-force-generator
[Service]
Environment=SYSTEMD_SULOGIN_FORCE=1
EOF
}
if have_some_karg 'systemd.unit=rescue.target' rescue single s S 1; then
    write_dropin rescue
elif have_some_karg 'systemd.unit=emergency.target' emergency '-b' ; then
    write_dropin emergency
fi
"""
NO_WORD = BASE.replace(" rescue single", " single")


def check(folder: Path, text: str | None, mode: int = 0o755) -> subprocess.CompletedProcess:
    """build.sh's check, with a file of this test in the place of the base's generator. TEXT None: there is no file."""
    build = (REPO / "image/build/build.sh").read_text()
    assert f"\ng={GENERATOR}\n" in build, "build.sh does not look for the base's generator"
    start = build.index(f"\ng={GENERATOR}\n")
    block = build[start:build.index("exit 1; }", start) + len("exit 1; }")]
    generator = folder / "coreos-sulogin-force-generator"
    if text is not None:
        generator.write_text(text)
        generator.chmod(mode)
    return subprocess.run(["bash", "-c", "set -euo pipefail\n" + block.replace(GENERATOR, str(generator))], capture_output=True, text=True)


def test_the_build_goes_on_with_a_base_that_opens_rescue_mode(tmp_path):
    done = check(tmp_path, BASE)
    assert done.returncode == 0, done.stderr


@pytest.mark.parametrize("text, mode", [
    (None, 0o755), (BASE, 0o644), (NO_WORD, 0o755), (NO_WORD + "# if have_some_karg rescue single; then\n", 0o755), (BASE.replace("FORCE=1\nEOF", "FORCE=0\nEOF"), 0o755),
], ids=["no generator", "it does not run", "the word rescue is gone", "the word is in a comment only", "sulogin is not forced"])
def test_the_build_stops_when_the_base_no_longer_opens_rescue_mode(tmp_path, text, mode):
    done = check(tmp_path, text, mode)
    assert done.returncode == 1 and "forgotten login password would fail" in done.stderr, (done.returncode, done.stderr)
