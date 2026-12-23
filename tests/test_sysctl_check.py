"""image/build/sysctl-check.py: a file of the base must not take back a kernel setting of TGOS (D-221, D-222, D-244, D-270)."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
CHECK = REPO / "image/build/sysctl-check.py"
OURS = REPO / "image/files/usr/lib/sysctl.d"
ATTACH = "usr/lib/sysctl.d/60-tgos-attach.conf"


def check(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(CHECK), "--root", str(root)], capture_output=True, text=True)


@pytest.fixture
def root(tmp_path):
    shutil.copytree(OURS, tmp_path / "usr/lib/sysctl.d")
    (tmp_path / "usr/lib/sysctl.d/10-default-yama-scope.conf").write_text("kernel.yama.ptrace_scope = 0\n")
    return tmp_path


@pytest.mark.parametrize("name, text, says", [
    (None, "", None),
    ("usr/lib/sysctl.d/99-x.conf", "# kernel.yama.ptrace_scope = 0\n;kernel.yama.ptrace_scope = 0\nkernel.yama.other = 0\n", None),
    ("usr/lib/sysctl.d/60-a.conf", "kernel.yama.ptrace_scope = 0\n", None),                              # before TGOS's
    ("usr/lib/sysctl.d/99-x.conf", "kernel.yama.ptrace_scope = 0\n", "/usr/lib/sysctl.d/99-x.conf sets 0 after it"),
    ("usr/lib/sysctl.d/99-x.conf", "-kernel/yama/ptrace_scope=0\n", "sets 0 after it"),
    ("etc/sysctl.d/60-tgos-z.conf", "vm.mmap_rnd_bits = 28\n", "/etc/sysctl.d/60-tgos-z.conf sets 28 after it"),
    ("usr/local/lib/sysctl.d/70-x.conf", "dev.tty.ldisc_autoload=1\n", "sets 1 after it"),
    ("etc/sysctl.d/60-tgos-attach.conf", "", "sets kernel.yama.ptrace_scope = 1, and /usr/lib/sysctl.d/10-default-yama-scope.conf sets 0 after it"),
    ("run/sysctl.d/60-tgos-io-uring.conf", "", "sets kernel.io_uring_disabled = 1, and another file hides it"),
    (ATTACH, "# nothing\n", f"/{ATTACH} sets nothing"),
    ("usr/lib/sysctl.d/10-x.conf", "net.ipv4.conf.eth0.accept_redirects = 1\n", "sets net.ipv4.conf.*.accept_redirects = 0, and /usr/lib/sysctl.d/10-x.conf sets net.ipv4.conf.eth0.accept_redirects = 1"),
    ("usr/lib/sysctl.d/99-x.conf", "net/ipv6/conf/wl*/accept_redirects = 1\n", "sets net.ipv6.conf.wl*.accept_redirects = 1"),
    ("usr/lib/sysctl.d/99-x.conf", "-net.ipv4.conf.eth0.accept_redirects\n", "sets net.ipv4.conf.eth0.accept_redirects = nothing"),
    ("usr/lib/sysctl.d/99-x.conf", "net.ipv4.conf.eth0.accept_redirects = 0\nnet.ipv4.conf.*.rp_filter = 2\nnet.ipv4.conf.*.accept_r?_x = 1\nnet.*.accept_redirects = 1\n", None),
    ("usr/lib/sysctl.d/99-x.conf", "net.ipv4.conf.*.accept_* = 1\n", "sets net.ipv4.conf.*.accept_* = 1"),
    ("usr/lib/sysctl.d/99-x.conf", "net.ipv[46].conf.*.accept_redirects = 1\n", "sets net.ipv[46].conf.*.accept_redirects = 1"),
    ("usr/lib/sysctl.d/99-x.conf", "net.ipv?.conf.w*0.accept_redirects = 1\n", "sets net.ipv?.conf.w*0.accept_redirects = 1"),
    ("usr/lib/sysctl.d/99-x.conf", "/net/ipv4/conf/*/accept_redirects = 1\n", "sets net.ipv4.conf.*.accept_redirects = 0, and /usr/lib/sysctl.d/99-x.conf sets 1 after it"),
    ("usr/lib/sysctl.d/99-x.conf", "net.core.bpf_jit_* = 0\n", None),                                    # TGOS has the whole name, which goes before a pattern
], ids=["TGOS's files", "comments and other names", "an earlier name", "a later name", "by its path", "from /etc", "from /usr/local", "hidden by an empty file, and the base's holds", "hidden by an empty file", "without a line", "one card, in an earlier file", "some cards, by their path", "one card left out", "one card with the same value, and other settings", "a wider pattern", "a pattern for both", "a pattern across", "with a slash in front", "a pattern over a whole name"])
def test_a_later_file_stops_the_build(root, name, text, says):
    if name:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    done = check(root)
    assert (done.returncode, done.stderr) == (0, "") if says is None else done.returncode == 1 and says in done.stderr, done


def test_a_link_that_leads_nowhere_hides_a_file(root):
    (root / "etc/sysctl.d").mkdir(parents=True)
    (root / "etc/sysctl.d/99-sysctl.conf").symlink_to("../sysctl.conf")                                  # as in Bazzite, which has the file
    assert check(root).returncode == 0
    (root / "etc/sysctl.conf").write_text("vm.mmap_rnd_bits = 30\n")
    assert "/etc/sysctl.d/99-sysctl.conf sets 30 after it" in check(root).stderr
    (root / "etc/sysctl.d/60-tgos-attach.conf").symlink_to("/dev/null")
    assert "sets kernel.yama.ptrace_scope = 1, and /usr/lib/sysctl.d/10-default-yama-scope.conf sets 0" in check(root).stderr


def test_no_files_and_the_step_in_the_build(tmp_path):
    assert check(tmp_path).returncode == 1
    lines = (REPO / "image/build/build.sh").read_text().splitlines()
    assert 'python3 "$CTX/image/build/sysctl-check.py"' in lines
