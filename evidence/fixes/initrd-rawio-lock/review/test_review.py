"""Review tests for E-264 (abcdf43). Each test says whether it fails on the current code (F) or passes (P: a checked claim)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tests"))
spec = importlib.util.spec_from_file_location("pin_tests", ROOT / "tests/test_pin_initrd_scripts.py")
pt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pt)
CLEAR, FULL = pt.CLEAR, pt.FULL
NO_OSTREE = pt.NO_OSTREE
SCRIPT = "tgos-measure-deployment.sh"


def measure(tmp_path, proc):
    return pt.run(tmp_path, SCRIPT, NO_OSTREE, tpm2=True, proc=proc)


def add_status(proc, pid, lines):
    d = proc / str(pid)
    d.mkdir(parents=True, exist_ok=True)
    (d / "status").write_text(lines)
    return d


def test_RL1_zombie_leader_with_live_thread_holding_rawio(tmp_path):
    """F. A thread-group leader in state Z whose other thread still runs: /proc/PID/stat says Z, so the script skips the
    whole group and never reads /proc/PID/task/*."""
    proc = pt.fake_proc(tmp_path, others=((500, "Z", 0, CLEAR),))
    t = proc / "500/task/501"
    t.mkdir(parents=True)
    (t / "status").write_text(f"CapBnd:\t{FULL}\n")
    (t / "stat").write_text("501 (worker) S 1 500 500 0 -1 4194560 0 0 0 0 1 2 0 0 20 0 2 0 100 0 0\n")
    rc, calls = measure(tmp_path, proc)
    assert calls == ["tgos-deployment:unpinned:rawio-holder"], calls


def test_RL2_existing_process_with_unreadable_status_is_treated_as_clean(tmp_path):
    """F. stat is readable (the process exists) but status has no CapBnd line / cannot be read: the script `continue`s,
    against its own rule 'an unreadable value counts as the capability'. The existing test even pins this as 'pinned'."""
    proc = pt.fake_proc(tmp_path, others=((500, "S", 0, None),))
    rc, calls = measure(tmp_path, proc)
    assert calls == ["tgos-deployment:unpinned:rawio-holder"], calls


@pytest.mark.parametrize("field", ["CapPrm", "CapEff", "CapInh", "CapAmb"])
def test_RL3_process_with_rawio_in_other_sets_but_not_in_bset(tmp_path, field):
    """F. A process that dropped only its bounding set (prctl PR_CAPBSET_DROP) keeps CAP_SYS_RAWIO in permitted/effective
    and can still write /sys/kernel/iommu_groups/N/type; the scan reads CapBnd only."""
    proc = pt.fake_proc(tmp_path, others=((500, "S", 0, CLEAR),))
    st = proc / "500/status"
    st.write_text(st.read_text() + f"{field}:\t{FULL}\n")
    rc, calls = measure(tmp_path, proc)
    assert calls == ["tgos-deployment:unpinned:rawio-holder"], calls


def test_RL4_no_stray_file_at_repo_root():
    """F. abcdf43 adds an empty file named CAP_SYS_RAWIO at the repository root (a shell redirect typo)."""
    assert not (ROOT / "CAP_SYS_RAWIO").exists()


def test_RL5_a_holder_is_named_in_the_log():
    """F. A failing start leaves no trace of which process held the capability: only the word is printed."""
    text = (pt.PIN / SCRIPT).read_text()
    line = next(ln for ln in text.splitlines() if "unpinned:rawio-holder" in ln and "measure " in ln)
    assert "echo" in line or "$d" in line, line


def test_RL6_measure_test_helper_does_not_silently_use_the_real_proc():
    """F. run() replaces PROC only `if "\\nPROC=/proc\\n" in text`: if the line is reworded, the tests read the host's /proc
    and still pass or fail by the host. For the measure script the replacement should be asserted."""
    src = (ROOT / "tests/test_pin_initrd_scripts.py").read_text()
    assert 'assert "\\nPROC=/proc\\n" in text' in src or 'if "\\nPROC=/proc\\n" in text' not in src


# --- claims that hold (P) ------------------------------------------------------------------------------------------
def test_P_comm_with_newline_and_paren_space(tmp_path):
    """P. A comm holding a newline and ') ' is parsed right (fields after the LAST ') ')."""
    proc = pt.fake_proc(tmp_path, others=((500, "S", 2097152, FULL), (501, "S", 0, CLEAR)))
    (proc / "500/stat").write_text("500 (a\n) S 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0\n) x) S 0 500 500 0 -1 2097152 0 0\n")
    rc, calls = measure(tmp_path, proc)
    assert calls == ["tgos-deployment:unpinned:no-ostree"], calls


def test_P_nonnumeric_flags_are_treated_as_user_process(tmp_path):
    proc = pt.fake_proc(tmp_path, others=((500, "S", "zz", FULL),))
    rc, calls = measure(tmp_path, proc)
    assert calls == ["tgos-deployment:unpinned:rawio-holder"], calls


def test_P_glob_off_after_the_scan(tmp_path):
    text = (pt.PIN / SCRIPT).read_text()
    i = text.index('for d in "$PROC"')
    assert text[i - 20:i].count("set +f") == 1 and "\nset -f\n" in text[i:]
