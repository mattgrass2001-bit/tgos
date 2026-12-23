"""`ujust setup-luks-tpm-unlock` (KI-135, KI-316, D-269): the encrypted disk opens with the TPM and a PIN, and no initramfs is built on the PC. The VM case is an-encrypted-disk-and-the-security-chip."""
import importlib.machinery
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tgos.policy import initramfs

REPO = Path(__file__).resolve().parent.parent
PROGRAM = REPO / "image/files/usr/libexec/luks-enable-tpm2-autounlock"
UUID, OTHER = "0f5e3a3e-6c2b-4c7e-9d6c-0a1b2c3d4e5f", "11111111-2222-3333-4444-555555555555"

loader = importlib.machinery.SourceFileLoader("disk_unlock", str(PROGRAM))
du = importlib.util.module_from_spec(importlib.util.spec_from_loader("disk_unlock", loader))
was, sys.dont_write_bytecode = sys.dont_write_bytecode, True                       # no __pycache__ beside the image's files
try:
    loader.exec_module(du)
finally:
    sys.dont_write_bytecode = was


class Pc:
    """A PC with an encrypted disk; the programs that the tool runs answer from here."""

    def __init__(self, root: Path):
        self.root, self.tokens, self.luks2, self.fails, self.status = root, {}, True, "", {"deployments": [{"booted": True}]}
        self.ran, self.answers, self.stopped = [], [], ""
        for d in ("proc", "dev/disk/by-uuid", "sys/class/tpm/tpm0"):
            (root / d).mkdir(parents=True)
        self.line(f"BOOT_IMAGE=(hd0,gpt2)/x rd.luks.uuid=luks-{UUID} root=UUID=x ro")
        for uuid in (UUID, OTHER):
            (root / "dev/disk/by-uuid" / uuid).write_text("")
        (root / "sys/class/tpm/tpm0/tpm_version_major").write_text("2\n")
        self.processor("GenuineIntel", 6)

    def line(self, text: str) -> None:
        (self.root / "proc/cmdline").write_text(text + "\n")

    def processor(self, maker: str, family: int) -> None:
        one = f"processor\t: 0\nvendor_id\t: {maker}\ncpu family\t: {family}\nmodel\t\t: 1\nflags\t\t: a b\npower management:\n\n"
        (self.root / "proc/cpuinfo").write_text(one * 2)

    def run(self, cmd, **kw):
        self.ran.append(list(cmd))
        if self.stopped and self.stopped in " ".join(cmd):
            raise KeyboardInterrupt
        out = {"cryptsetup": json.dumps({"tokens": self.tokens}), "rpm-ostree": json.dumps(self.status)}.get(cmd[0], "")
        code = int(cmd[1] == "isLuks" and not self.luks2 or bool(self.fails) and self.fails in " ".join(cmd))
        return subprocess.CompletedProcess(cmd, code, out, "it failed")

    def ask(self, question=""):
        print(question, end="")
        if not self.answers:
            raise EOFError
        return self.answers.pop(0)

    @property
    def enrolled(self) -> list[list[str]]:
        return [c for c in self.ran if c[0] == "systemd-cryptenroll"]


@pytest.fixture
def pc(tmp_path, monkeypatch):
    pc = Pc(tmp_path)
    monkeypatch.setattr(du, "ROOT", tmp_path)
    monkeypatch.setattr(du.subprocess, "run", pc.run)
    monkeypatch.setattr("builtins.input", pc.ask)
    monkeypatch.setattr(du.os, "geteuid", lambda: 0)
    return pc


DISK = f"/dev/disk/by-uuid/{UUID}"


def test_the_usual_answers_give_a_pin_and_build_nothing(pc, capsys):
    pc.answers = [""]
    assert du.main([]) == 0
    assert pc.enrolled == [["systemd-cryptenroll", "--tpm2-device=auto", "--tpm2-pcrs=7+14", "--tpm2-with-pin=yes", DISK]]
    assert not [c for c in pc.ran if "initramfs" in c]
    said = capsys.readouterr().out
    assert "passphrase keeps working" in said and "NOT a PC that is stolen" in said and "LUKS2 token PIN" in said


@pytest.mark.parametrize("answers, code", [(["n", "WITHOUT PIN"], 0), (["n", "yes"], 1), (["n", ""], 1), (["n", "without pin"], 1), (["n"], 1), ([], 1)])
def test_without_a_pin_only_when_it_is_typed_out(pc, answers, code):
    pc.answers = answers
    assert du.main([]) == code
    assert [c[3] for c in pc.enrolled] == (["--tpm2-with-pin=no"] if code == 0 else [])


@pytest.mark.parametrize("token, word", [({"tpm2-pin": True}, "with a PIN"), ({}, "WITHOUT a PIN")])
def test_a_key_from_before_is_replaced_in_one_step(pc, capsys, token, word):
    pc.tokens = {"0": {"type": "systemd-tpm2", **token}, "1": {"type": "systemd-recovery"}}
    pc.answers = ["", ""]
    assert du.main([]) == 0 and word in capsys.readouterr().out
    assert len(pc.enrolled) == 1 and "--wipe-slot=tpm2" in pc.enrolled[0] and "--tpm2-with-pin=yes" in pc.enrolled[0]
    pc.answers = ["n"]
    assert du.main([]) == 1 and len(pc.enrolled) == 1


def test_another_token_is_no_key_of_the_chip(pc):
    pc.tokens, pc.answers = {"0": {"type": "systemd-fido2"}}, [""]
    assert du.main([]) == 0 and "--wipe-slot=tpm2" not in pc.enrolled[0]


def test_every_disk_that_the_start_opens_gets_a_key(pc):
    pc.line(f'rd.luks.uuid={UUID} "rd.luks.name={OTHER}=games" rd.luks.uuid=luks-{UUID.upper()} rd.luks.options=discard')
    pc.answers = [""]
    assert du.main([]) == 0 and [c[-1] for c in pc.enrolled] == [DISK, f"/dev/disk/by-uuid/{OTHER}"]


@pytest.mark.parametrize("wrong, says", [
    (lambda pc: pc.line("root=UUID=x ro"), "opens no encrypted disk"), (lambda pc: pc.line("rd.luks.uuid=luks-0f5e"), "in a way that this program does not know"),
    (lambda pc: pc.line("rd.luks.uuid=/../../../etc/passwd"), "in a way that this program does not know"), (lambda pc: (pc.root / "dev/disk/by-uuid" / UUID).unlink(), "is not there"),
    (lambda pc: (pc.root / "sys/class/tpm/tpm0/tpm_version_major").unlink(), "no TPM 2.0"), (lambda pc: (pc.root / "sys/class/tpm/tpm0/tpm_version_major").write_text("1\n"), "no TPM 2.0"),
    (lambda pc: setattr(pc, "luks2", False), "LUKS1"), (lambda pc: setattr(pc, "fails", "luksDump"), "cryptsetup failed"),
], ids=["no encryption", "half a number", "a path", "no such disk", "no chip", "an old chip", "LUKS1", "cryptsetup fails"])
def test_it_says_why_it_cannot_and_changes_nothing(pc, capsys, wrong, says):
    wrong(pc)
    pc.answers = ["", "", ""]
    assert du.main([]) == 1 and not pc.enrolled and says in capsys.readouterr().err


def test_a_key_that_could_not_be_written_is_no_success(pc, capsys):
    pc.fails, pc.answers = "systemd-cryptenroll", [""]
    assert du.main([]) == 1
    done = capsys.readouterr()
    assert "Done." not in done.out and "your passphrase works as before" in done.err


BUILT = {"regenerate-initramfs": True, "initramfs-args": ["--force-add", "tpm2-tss"]}


@pytest.mark.parametrize("first, answers, back", [
    (BUILT, ["", ""], True), (BUILT, ["", "n"], False), ({"regenerate-initramfs": True, "initramfs-args": ["--force-add", "nfs"]}, [""], False), ({"regenerate-initramfs": True}, [""], False),
    ({"regenerate-initramfs": False, "initramfs-args": ["tpm2-tss"]}, [""], False)], ids=["from an earlier run", "no", "the owner's own", "without words", "not in use"])
def test_only_an_initramfs_from_an_earlier_run_is_taken_back(pc, first, answers, back):
    pc.status, pc.answers = {"deployments": [first, BUILT]}, answers
    assert du.main([]) == 0 and not pc.answers
    assert (["rpm-ostree", "initramfs", "--disable"] in pc.ran) == back


def test_an_answer_of_rpm_ostree_that_cannot_be_read_stops_nothing(pc):
    pc.fails, pc.answers = "rpm-ostree status", [""]
    assert du.main([]) == 0
    pc.fails, pc.status, pc.answers = "", {}, [""]
    assert du.main([]) == 0


def test_only_root_runs_it(pc, monkeypatch):
    assert du.main(["--help"]) == 1 and du.main(["--remove", "x"]) == 1 and not pc.ran
    monkeypatch.setattr(du.os, "geteuid", lambda: 1000)
    assert du.main([]) == 1 and du.main(["--remove"]) == 1 and not pc.ran


@pytest.mark.parametrize("maker, family, warned", [("AuthenticAMD", 23, True), ("AuthenticAMD", 25, True), ("AuthenticAMD", 26, False), ("GenuineIntel", 6, False), ("GenuineIntel", 25, False)])
def test_it_warns_where_the_chip_can_be_read(pc, capsys, maker, family, warned):
    pc.processor(maker, family)
    pc.answers = [""]
    assert du.main([]) == 0 and ("a short PIN is guessed quickly" in capsys.readouterr().out) == warned


def test_ctrl_c_ends_it_without_a_traceback(pc, capsys, monkeypatch):
    pc.answers, pc.stopped = [""], "systemd-cryptenroll"
    assert du.main([]) == 1 and "Your passphrase works as before" in capsys.readouterr().err
    monkeypatch.setattr("builtins.input", lambda question: (_ for _ in ()).throw(KeyboardInterrupt))
    assert du.main([]) == 1 and "Your passphrase works as before" in capsys.readouterr().err


WIPE = ["systemd-cryptenroll", "--wipe-slot=tpm2"]


def test_the_way_back_takes_every_key_of_the_chip_away(pc, capsys):
    pc.line(f"rd.luks.uuid={UUID} rd.luks.name={OTHER}=games")
    pc.tokens, pc.answers, pc.status = {"0": {"type": "systemd-tpm2"}}, ["y", ""], {"deployments": [BUILT]}
    assert du.main(["--remove"]) == 0 and pc.enrolled == [[*WIPE, DISK], [*WIPE, f"/dev/disk/by-uuid/{OTHER}"]]
    assert ["rpm-ostree", "initramfs", "--disable"] in pc.ran and "The start asks for the passphrase" in capsys.readouterr().out


@pytest.mark.parametrize("answers", [[""], ["n"], []])
def test_the_way_back_needs_a_yes(pc, answers):
    pc.tokens, pc.answers = {"0": {"type": "systemd-tpm2"}}, answers
    assert du.main(["--remove"]) == 1 and not pc.enrolled


def test_the_way_back_without_a_key_or_with_an_error(pc, capsys):
    assert du.main(["--remove"]) == 0 and not pc.enrolled and "The chip has no key" in capsys.readouterr().out
    pc.tokens, pc.answers, pc.fails = {"0": {"type": "systemd-tpm2"}}, ["y"], "--wipe-slot"
    assert du.main(["--remove"]) == 1 and "could not take the key" in capsys.readouterr().err


def test_bazzites_second_name_calls_the_same_program():
    other = PROGRAM.with_name("luks-disable-tpm2-autounlock")
    assert other.read_text().splitlines()[-1] == f"exec /{PROGRAM.relative_to(REPO / 'image/files')} --remove"


def test_the_words_are_those_of_systemd_cryptenroll():
    said = subprocess.run(["systemd-cryptenroll", "--help"], capture_output=True, text=True, timeout=20).stdout
    if not said:
        pytest.fail("systemd-cryptenroll says nothing")
    for word in ("--tpm2-device", "--tpm2-pcrs", "--tpm2-with-pin", "--wipe-slot"):
        assert re.search(rf"^\s+{word}=", said, re.M), word


def entries(*leave: str) -> dict:
    return {n: initramfs.Entry(0o100755, b"") for group in initramfs.DISK_UNLOCK for n in group if n not in leave}


def test_the_build_stops_when_the_initramfs_cannot_open_a_disk():
    assert initramfs.disk_unlock_problems(entries()) == []
    for group in initramfs.DISK_UNLOCK:
        assert [group[0] in p for p in initramfs.disk_unlock_problems(entries(*group))] == [True]
        assert len(group) == 1 or initramfs.disk_unlock_problems(entries(group[0])) == []
    assert "initramfs.disk_unlock_problems(entries)" in (REPO / "image/build/build.sh").read_text()
