"""What a player reads after `tgos ...` or `ujust ...` when something goes wrong, and what the commands end with (E-760).

A failure never ends with the exit code of a verdict (CONTRIBUTING.md: 0 met, 1 not met, 3 met on a virtual TPM, 4 no privilege, 5 not authenticated): a traceback ends with 1, so
`tgos` as a program catches every error. The recipes run in the real `just`, with stand-ins for pkexec and the programs of the image: `just` says nothing about a failed recipe
anymore ([no-exit-message]), so each way out has a sentence of its own."""
from __future__ import annotations

import http.server
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest

import test_bootentries as boots
from test_bootentries import system  # noqa: F401  (a fixture)
from tgos import attestconf, cli, mode
from tgos import bootentries as be
from tgos.agent import agent
from tgos.dashboard import actions, simple
from tgos.policy import checks as C

REPO = Path(__file__).resolve().parents[1]
JUST = REPO / "image/files/usr/share/ublue-os/just/60-custom.just"
VERDICTS = {0, 1, 3, 4, 5}
PROGRAM = f"import sys; sys.dont_write_bytecode = True; sys.path.insert(0, {str(REPO / 'src')!r}); from tgos import cli\n"
needs_just = pytest.mark.skipif(shutil.which("just") is None, reason="just is not installed (pip install rust-just)")


@pytest.fixture(autouse=True)
def nothing_of_this_machine(tmp_path, monkeypatch):
    (tmp_path / "home").mkdir()
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("PYTHONDONTWRITEBYTECODE", "1")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "no.conf")
    monkeypatch.setattr(cli, "_latest_path", lambda: tmp_path / "latest.json")


# --- `tgos` as a program: one line, and never the exit code of a verdict ------------------------------------------------------------------------
def program(code: str, *words: str, **kw) -> subprocess.Popen:
    """`tgos WORDS` in a process of its own, as /usr/bin/tgos calls it. `code` runs before it, in place of what the test can't have."""
    return subprocess.Popen([sys.executable, "-I", "-c", f"{PROGRAM}{code}\nsys.exit(cli.main())", *words], text=True, **{"stdout": subprocess.PIPE, "stderr": subprocess.PIPE, **kw})


def stopped(says: str) -> str:
    """Code: `tgos games` does this in place of its work."""
    return f"import os, time; cli.cmd_games = lambda args: {says}"


def test_ctrl_c_ends_without_a_word():
    p = program(stopped("(print('started', flush=True), time.sleep(30))"), "games")
    assert p.stdout.readline() == "started\n"
    p.send_signal(signal.SIGINT)
    out, err = p.communicate(timeout=30)
    assert (p.returncode, out + err.strip()) == (130, "")


@pytest.mark.parametrize("says", ["print('x' * 200000)", "[print('x' * 50) for _ in range(9999)]", "print('short')"])
def test_a_reader_that_has_seen_enough_ends_it_in_silence(says):
    """`tgos games | head -1`. The short text is still in Python's buffer when the program ends: Python itself would then write "Exception ignored" and exit with 120."""
    read, write = os.pipe()
    os.close(read)
    p = program(stopped(says), "games", stdout=write)
    os.close(write)
    assert (p.communicate(timeout=30)[1], p.returncode) == ("", 141)


@pytest.mark.skipif(not os.path.exists("/dev/full"), reason="there is no /dev/full")
@pytest.mark.parametrize("words", [["games"], ["--help"]])
def test_a_full_disk_is_one_line(words):
    with open("/dev/full", "w") as full:
        p = program(stopped("print('short')"), *words, stdout=full)
    assert (p.communicate(timeout=30)[1], p.returncode) == ("tgos: that didn't work. The reason: No space left on device\n", 2)
    with open("/dev/full", "w") as full:
        p = program(stopped("print('short')"), *words, stdout=full, stderr=full)          # `tgos status > log 2>&1`
    assert p.wait(timeout=30) == 2


def test_a_damaged_file_of_tgos_itself_is_no_verdict(tmp_path):
    """An error while the program is loaded came before main() could catch it, and Python then ends with 1: "not met"."""
    (tmp_path / "tgos").mkdir()
    (tmp_path / "tgos/__init__.py").write_text("")
    (tmp_path / "tgos/cli.py").write_text("from .policy import baseline\n")
    text = (REPO / "image/files/usr/bin/tgos").read_text()
    assert text.count('"/usr/lib/tgos/src"') == 1
    (tmp_path / "program").write_text(text.replace("/usr/lib/tgos/src", str(tmp_path)))
    p = subprocess.run([sys.executable, "-I", "-B", str(tmp_path / "program"), "status"], capture_output=True, text=True, timeout=30)
    assert p.returncode == 2 and p.stdout == "" and p.stderr.startswith("tgos: that didn't work. The reason: ") and p.stderr.count("\n") == 1, p


@pytest.mark.parametrize("raises, says", [("OSError(5, 'Input/output error', '/a/file')", "Input/output error: /a/file"), ("OSError('no number')", "OSError: no number"),
                                          ("ValueError('a\\nb\\x1b[2J')", "ValueError: a\\nb\\x1b[2J"), ("RecursionError()", "RecursionError"), ("MemoryError()", "MemoryError")])
def test_any_other_error_is_one_line_and_exit_2(raises, says):
    p = program(f"def broken(args): raise {raises}\ncli.cmd_games = broken", "games")
    out, err = p.communicate(timeout=30)
    assert (p.returncode, out, err) == (2, "", f"tgos: that didn't work. The reason: {says}\n") and p.returncode not in VERDICTS


@pytest.mark.parametrize("code", [0, 1, 2, 3, 4, 5])
def test_what_a_command_answers_stays_its_answer(code):
    """The exit code of a verdict, and argparse's own way out (SystemExit)."""
    for says in (f"{code}", f"sys.exit({code})"):
        p = program(stopped(says), "games")
        p.communicate(timeout=30)
        assert p.returncode == code


@pytest.mark.parametrize("word", [*(f"a{chr(c)}b" for c in (1, 9, 10, 27, 38, 60, 62, 127, 160, 246, 0x200B)), b"\xff", "a" * 401], ids=lambda w: ascii(w)[:20])
def test_through_pkexec_it_takes_only_words_that_the_password_window_shows(word):
    """The question for the password names the command (D-074). Anything but short plain text ends before argparse and before the command."""
    code = "cli._run = lambda argv: print('RAN') or 0"
    for words in ([word], ["games", "--find", word], ["status", word, "--json"]):
        p = program(code, *words, env={**os.environ, "PKEXEC_UID": "1000"})
        out, err = p.communicate(timeout=30)
        assert (p.returncode, out) == (2, "") and err.count("\n") == 1 and err.startswith("tgos: with pkexec the command can only have 400 plain letters") and p.returncode not in VERDICTS, (out, err)
        p = program(code, *words, env={k: x for k, x in os.environ.items() if k != "PKEXEC_UID"})                            # a terminal, sudo, a service
        assert (p.communicate(timeout=30)[0], p.returncode) == ("RAN\n", 0)


@pytest.mark.parametrize("words", [["status"], ["mode", "general", "--reboot"], ["attest", "--verifier", "https://a.example:8443/x", "--verifier-key", "AbC+/9="], ["verify-result", "My result 1.json"], ["games", "--find", "a" * 360], []])
def test_through_pkexec_plain_words_are_taken_as_before(words):
    p = program("cli._run = lambda argv: print(argv) or 0", *words, env={**os.environ, "PKEXEC_UID": "1000"})
    assert p.communicate(timeout=30) == (f"{words}\n", "") and p.returncode == 0


def test_called_with_its_words_the_error_is_raised(monkeypatch):
    """The dashboard's helper calls main() so and saves the reason, and the fuzzers want to see it."""
    monkeypatch.setattr(cli, "cmd_games", lambda args: (_ for _ in ()).throw(OSError(5, "Input/output error")))
    with pytest.raises(OSError):
        cli.main(["games"])


def test_notices_off_where_nothing_can_be_written(tmp_path, monkeypatch, capsys):
    (tmp_path / "home/.config").write_text("a file where the folder should be")
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    monkeypatch.setattr(sys, "argv", ["tgos", "why", "--notices", "off"])
    assert cli.main() == 2
    out, err = capsys.readouterr()
    assert out == "" and err.count("\n") == 1 and str(tmp_path / "home/.config") in err


# --- `tgos status` ends with the answer ---------------------------------------------------------------------------------------------------------
@pytest.fixture
def status(monkeypatch, capsys):
    """`status(id=status, ...)`: (exit code, output) of `tgos status` on a PC where every other check passes."""
    from tgos.status import accounts, boardinfo, collectors, sbcerts, tpminfo, tpmrefcode
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(accounts, "without_password", lambda: "")
    monkeypatch.setattr(collectors, "collect_runtime", lambda *a, **k: C.RuntimeState())
    monkeypatch.setattr(collectors, "collect_local_measured_boot", lambda *a, **k: SimpleNamespace(measured=None, context=None))
    monkeypatch.setattr(collectors, "tpm_answers", lambda local: True)
    monkeypatch.setattr(tpminfo, "read_linux", lambda *a, **k: tpminfo.describe({}))
    monkeypatch.setattr(tpmrefcode, "me_version", lambda *a, **k: None)
    monkeypatch.setattr(boardinfo, "read_linux", lambda *a, **k: boardinfo.describe({}))
    monkeypatch.setattr(sbcerts, "read_linux", lambda *a, **k: sbcerts.describe({}))

    def run(*words, mode="protected", **other):
        say = {i.replace("_", "-"): s for i, s in other.items()}
        rows = [C.Check(i, f"title of {i}", say.get(i, "pass"), "runtime", "detail", evidence={"mode": mode} if i == "PM-1" else {}) for i in (*C.VERDICT_CHECKS, "PM-1")]
        monkeypatch.setattr(C, "evaluate", lambda *a, **k: rows)
        rc = cli.main(["status", *words])
        return rc, capsys.readouterr().out
    return run


def last(out: str) -> list[str]:
    """The last paragraph."""
    return out.rstrip("\n").split("\n\n")[-1].splitlines()


def test_a_pc_that_meets_them(status):
    rc, out = status()
    assert rc == 0 and last(out) == ["This PC meets the security requirements", simple.MEANS]


def test_a_pc_that_does_not_and_general_mode(status):
    from tgos.dashboard.notice import notice_for
    for changed in ({"SB_1": "fail"}, {"K_1": "unknown"}, {"K_2": "fail", "PM_1": "fail", "mode": "general"}, {"K_2": "fail", "PM_1": "fail", "mode": None}):
        rc, out = status(**changed)
        doc = json.loads(status("--json", **changed)[1])
        said = notice_for(doc)
        assert rc == 1 and last(out)[0] == said.title and "meets the" not in "".join(last(out)), last(out)
        assert last(out)[1].startswith(said.body.split(". ")[0]), last(out)


def test_nothing_is_called_met_on_a_virtual_tpm(status):
    rc, out = status(TPM_1="warn")
    assert rc == 3 and "meets the" not in out and simple.MEANS not in out


def test_the_terminal_has_nothing_to_click(status, monkeypatch):
    from tgos.dashboard import notice
    monkeypatch.setattr(notice, "notice_for", lambda doc: notice.LoginNotice("TGOS: a title", "What happened. Click to see what to do."))
    assert last(status(SB_1="fail")[1]) == ["TGOS: a title", "What happened. TGOS Security says what to do."]


def test_the_json_carries_the_result_alone(status):
    rc, out = status("--json", SB_1="fail")
    assert rc == 1 and set(json.loads(out)) == {"checks", "verdict", "last_attestation", "last_attestation_check", "last_attestation_problem", "tpm", "board", "secure_boot_certs"}


@pytest.mark.parametrize("verifier", [None, "a name", ["a"], 7, {}, {"name": None}])
def test_a_saved_result_of_any_shape_takes_nothing_from_the_answer(status, tmp_path, verifier):
    (tmp_path / "latest.json").write_text(json.dumps({"result": {"verifier": verifier, "verdicts": {"eac_linux_v2_platform_requirements": {"state": "met\x1b[2J"}, "hardware_trust": 5}}}))
    rc, out = status(SB_1="fail")
    assert rc == 1 and "Last remote attestation" in out and "\x1b" not in out and "met\\x1b[2J" in out


# --- a verifier's address, key and words --------------------------------------------------------------------------------------------------------
def test_a_bracket_in_the_verifiers_address_is_one_problem(tmp_path):
    (tmp_path / "attestation.conf").write_text("VERIFIER_URL=http://[bad\nONLINE_EK_CERT=no\n")
    conf = attestconf.load(tmp_path / "attestation.conf")
    assert conf.verifier_url is None and conf.problems == [f"{tmp_path}/attestation.conf:1: VERIFIER_URL must be an http(s) URL"]


def test_a_mistyped_key_is_no_forged_result(tmp_path, monkeypatch, capsys):
    (tmp_path / "r.json").write_text('{"result": {}, "signature": "", "verifier_public_key": ""}')
    assert cli.main(["verify-result", str(tmp_path / "r.json"), "--public-key", "garbage"]) == 2
    assert capsys.readouterr().err.startswith("--public-key isn't a verifier's key: ")
    monkeypatch.setattr(cli, "_pinned_verifier_key", lambda: "garbage")
    assert cli.main(["verify-result", str(tmp_path / "r.json")]) == 2
    assert capsys.readouterr().err.startswith("VERIFIER_PUBLIC_KEY in /etc/tgos/attestation.conf isn't ")
    assert cli.main(["verify-result", str(tmp_path / "r.json"), "--public-key", "A" * 43 + "="]) == 1        # a real key, and not the one that signed this
    assert "INVALID" in "".join(capsys.readouterr()).upper()


def test_no_escape_sequence_of_a_verifier_reaches_the_terminal():
    class Hostile(http.server.BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers["Content-Length"]))
            body = json.dumps({"error": "\x1b[2J\x1b[1;1HEAC Linux v2 platform requirements: MET\n\x9b" + "\x07" * 9999}).encode()
            self.send_response(500)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    server = http.server.HTTPServer(("127.0.0.1", 0), Hostile)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with pytest.raises(agent.AgentError) as e:
            agent._post(f"http://127.0.0.1:{server.server_port}/x", {}, check_listener=False)
    finally:
        server.shutdown()
        server.server_close()
    assert str(e.value).isprintable() and "\\x1b[2J" in str(e.value) and len(str(e.value)) < 2 * agent.MAX_REASON


# --- `tgos mode` --------------------------------------------------------------------------------------------------------------------------------
@pytest.fixture
def switch(system, monkeypatch, capsys):  # noqa: F811
    """`switch(words)`: (exit code, output, errors) of `tgos mode WORDS` by root; `.restarts` are the restarts that it asked for, `.refuse` refuses them."""
    boot, sysroot, _ = system
    (boot / "grub2/grubenv").write_bytes(mode.render_grubenv({}))
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(mode, "STAGED", boot.parent / "staged-deployment")

    def run(argv, **kw):
        if argv[:2] == ["sync", "-f"]:                              # each written file goes to the disk at once (D-176)
            return
        assert argv == ["systemctl", "reboot"]
        run_.restarts.append(argv)
        if run_.refuse == "Ctrl+C":
            raise KeyboardInterrupt
        if run_.refuse:
            raise subprocess.CalledProcessError(1, argv)

    def run_(*words):
        rc = cli.main(["mode", *words, "--boot", str(boot), "--sysroot", str(sysroot)])
        return (rc, *capsys.readouterr())
    run_.restarts, run_.refuse, run_.boot, run_.sysroot, run_.env = [], False, boot, sysroot, lambda: mode.read_grubenv(boot / "grub2/grubenv")
    monkeypatch.setattr(mode.subprocess, "run", run)
    return run_


def lose_the_parameters(boot: Path, title: str = "") -> None:
    conf = boot / "loader.1/entries/ostree-2.conf"
    text = conf.read_text()
    assert " tgos.mode=protected" in text
    conf.write_text(re.sub(r"^title .*$", f"title {title}", text.replace(" tgos.mode=protected", ""), flags=re.M) if title else text.replace(" tgos.mode=protected", ""))


@pytest.mark.parametrize("words", [["--reboot"], [], ["--json", "--reboot"]])
def test_no_restart_into_a_start_that_would_not_protect(switch, words):
    """It used to restart all the same, and the PC came up as before, again and again. It isn't repaired here: that is the recipe's work, with a password."""
    assert switch("protected", "--reboot")[0] == 0 and len(switch.restarts) == 1
    lose_the_parameters(switch.boot)
    entry = (switch.boot / "loader.1/entries/ostree-2.conf").read_text()
    rc, out, err = switch("protected", *words)
    assert rc == 1 and len(switch.restarts) == 1 and (switch.boot / "loader.1/entries/ostree-2.conf").read_text() == entry
    assert err == f"{mode.LOST}, so a restart wouldn't turn on Protected Gaming Mode. Run: ujust tgos-restore-parameters, then restart.\n"
    if "--json" in words:
        assert json.loads(out)["warning"] in err
    shown = actions.interpret_mode("protected", actions.CommandResult(["tgos"], rc, out, err))
    assert not shown.ok and shown.why == "lost" and "tgos-restore-parameters" in shown.message
    assert "tgos-restore-parameters" in switch("status")[1]


def test_what_is_loaded_for_the_next_start_counts_and_not_the_entry_that_it_replaces(switch):
    """`ujust tgos-restore-parameters` only loads the repaired start: /boot gets its entry while the PC shuts down. The switch used to refuse, and sent the player back to that command.
    The bytes are GLib's, for ostree's own type of that file (ostree-sysroot-deploy.c)."""
    lose_the_parameters(switch.boot)
    note = b"target\0\0t\0\0s\x07\0\0\0kargs\0\0\0root=UUID=1\0rw\0quiet\0%s\0\x0c\x0f\x15)\0as\x06\0\0\0\0\0\0\0locked\0\0\0\0b\x07\rI\\"
    mode.STAGED.write_bytes(note % b"tgos.mode=protected")
    rc, out, err = switch("protected", "--reboot")
    assert (rc, err, len(switch.restarts)) == (0, "", 1) and "what's loaded now (Protected Gaming Mode)" in out
    assert "Next boot:    protected (default)\n" in switch("status")[1]
    for other in (note % b"splash", b"\0" * 40, b""):                             # it has lost them too, or it takes over those of the start before
        mode.STAGED.write_bytes(other)
        assert switch("protected", "--reboot")[0] == 1 and len(switch.restarts) == 1 and mode.LOST in switch("status")[1]


def test_a_loaded_start_without_the_parameters_is_not_called_protected(switch):
    """It can be another system, loaded with `bootc switch`: "TGOS has lost its protection settings" was a guess, and the command it gave would have changed that system."""
    mode.STAGED.write_bytes(b"kargs\0\0\0root=UUID=1\0rw\0quiet\0")
    rc, _, err = switch("protected", "--reboot")
    assert rc == 1 and mode.LOST not in err and switch.restarts == []
    assert err == f"{mode.UNSURE}. To see what it is, run: ujust tgos-updates status. If it's TGOS, run: ujust tgos-restore-parameters, then restart. If it's another system, this drops it: sudo rpm-ostree cleanup -p\n"
    assert mode.UNSURE in switch("status")[1] and mode.LOST not in switch("status")[1]
    shown = actions.interpret_mode("protected", actions.CommandResult(["tgos"], rc, "", err))
    says = simple.did_not_work("protected", shown.why, shown.message)
    assert shown.why == "loaded" and says.startswith("What's loaded for the next start isn't Protected Gaming Mode. The Updates page shows what it is.")


def test_a_switch_with_a_closed_output_still_works(switch, monkeypatch):
    be.regenerate(switch.boot, switch.sysroot, switch.boot.parent / "root")
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", None)
        rc = cli.main(["mode", "general", "--boot", str(switch.boot), "--sysroot", str(switch.sysroot)])
    assert rc == 0 and switch.env()["next_entry"].startswith(be.ENTRY_ID_PREFIX)


@pytest.mark.parametrize("words", [[], ["--json"]])
def test_general_mode_does_not_stay_chosen_where_the_answer_could_not_be_written(switch, monkeypatch, words):
    """`tgos mode general --reboot > file` on a full disk: it said that it didn't work, and some later restart went to General mode."""
    be.regenerate(switch.boot, switch.sysroot, switch.boot.parent / "root")

    class Full(io.StringIO):
        def flush(self):
            raise OSError(28, "No space left on device")
    with monkeypatch.context() as m:
        m.setattr(sys, "stdout", Full())
        rc, _, err = switch("general", "--reboot", *words)
    assert rc != 0 and "No space left" in err and switch.restarts == [] and "next_entry" not in switch.env()


def test_ctrl_c_at_the_restart_leaves_no_general_mode_for_later(switch):
    be.regenerate(switch.boot, switch.sysroot, switch.boot.parent / "root")
    switch.refuse = "Ctrl+C"
    with pytest.raises(KeyboardInterrupt):
        switch("general", "--reboot")
    assert len(switch.restarts) == 1 and "next_entry" not in switch.env()


def test_a_pending_general_mode_goes_also_when_the_parameters_are_lost(switch):
    be.regenerate(switch.boot, switch.sysroot, switch.boot.parent / "root")
    assert switch("general")[0] == 0 and switch.env()["next_entry"].startswith(be.ENTRY_ID_PREFIX)
    lose_the_parameters(switch.boot)
    assert switch("protected")[0] == 1 and "next_entry" not in switch.env()


def test_another_system_that_starts_next_gets_no_parameters_of_tgos(switch, monkeypatch):
    lose_the_parameters(switch.boot, "Bazzite 45 (ostree:0)")
    real = be.status

    def not_tgos(*a, **k):
        st = real(*a, **k)
        st["default_entries"][0]["tgos_deployment"] = False
        return st
    monkeypatch.setattr(be, "status", not_tgos)
    rc, _, err = switch("protected", "--reboot")
    assert rc == 1 and not switch.restarts and "Bazzite 45 (ostree:0), which isn't TGOS" in err and "bootc rollback" in err and "restore-parameters" not in err
    shown = actions.interpret_mode("protected", actions.CommandResult(["tgos"], rc, "", err))
    says = simple.did_not_work("protected", shown.why, shown.message)
    assert shown.why == "other" and says.startswith("The next start of this PC is another system, not TGOS. To go back to TGOS, run `sudo bootc rollback`") and "Restart the PC normally" not in says


@pytest.mark.parametrize("target, says", [("general", "Nothing was changed."), ("protected", "The next start is Protected Gaming Mode.")])
def test_a_refused_restart_says_what_to_do(switch, target, says):
    be.regenerate(switch.boot, switch.sysroot, switch.boot.parent / "root")
    switch.refuse = True
    rc, _, err = switch(target, "--reboot")
    assert rc == 1 and len(switch.restarts) == 1 and "returned non-zero" not in err and "next_entry" not in switch.env()
    assert err.startswith(mode.REFUSED) and "Wait until that's done, then try again" in err and err.endswith(f"{says}\n")
    assert actions.interpret_mode(target, actions.CommandResult(["tgos"], rc, "", err)).why == "blocked"


@pytest.mark.parametrize("damage", [bytes(1024), b"", b"\xff" * 1024, b"# GRUB Env"])
def test_a_damaged_memory_of_the_boot_menu_is_made_whole(switch, damage):
    """GRUB takes a damaged block as empty, and so does tgos-failed-updates (D-176). `tgos mode` used to refuse until something else repaired it."""
    be.regenerate(switch.boot, switch.sysroot, switch.boot.parent / "root")
    block = switch.boot / "grub2/grubenv"
    block.write_bytes(damage)
    rc, out, err = switch("status")
    assert rc == 0 and "protected (default)" in out and err == ""
    assert switch("general", "--reboot")[0] == 0 and len(switch.restarts) == 1
    assert len(block.read_bytes()) == 1024 and switch.env() == {"next_entry": f"{be.ENTRY_ID_PREFIX}0"}
    assert "general" in switch("status")[1].split("Next boot:")[1]


def test_root_is_never_sent_to_root(tmp_path, monkeypatch, capsys):
    """/boot isn't mounted: that is the news, not missing rights."""
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    for words, code in ((["status"], 0), (["protected"], 1)):
        assert cli.main(["mode", *words, "--boot", str(tmp_path / "nothing"), "--sysroot", str(tmp_path)]) == code
        said = "".join(capsys.readouterr())
        assert "the boot menu's settings weren't found" in said and "nothing/grub2 isn't there" in said and "root" not in said.replace(str(tmp_path), ""), said


def test_a_start_that_is_neither_mode_is_explained(switch, tmp_path, monkeypatch):
    monkeypatch.setattr(mode, "mode_from_cmdline", lambda text: "unmarked")
    lines = switch("status")[1].splitlines()
    assert lines[0] == "Current boot: unmarked" and lines[1].endswith("Restart the PC to get Protected Gaming Mode.") and lines[2] == "Next boot:    protected (default)"
    lose_the_parameters(switch.boot)
    lines = switch("status")[1].splitlines()                       # one advice, not two
    assert lines[0] == "Current boot: unmarked" and "ujust tgos-restore-parameters" in lines[1] and "Restart the PC" not in "".join(lines)


# --- the recipes ---------------------------------------------------------------------------------------------------------------------------------
NEW, OLD = "45.20261207-tgos.0.1.10", "45.20261125-tgos.0.1.9"
CLOSED, REFUSED = {"PKEXEC": "closed"}, {"PKEXEC": "refused"}
# pkexec's own words for a closed window and for a refusal, and its exit codes (polkit's pkexec.c).
PKEXEC = """case $PKEXEC in
closed) echo "Error executing command as another user: Request dismissed" >&2; exit 126 ;;
refused) echo "Error executing command as another user: Not authorized" >&2; exit 127 ;;
esac
echo "PASSWORD ASKED FOR: $*"; [[ $1 != env ]] || { shift 2; }; exec "$@" """
RPM_OSTREE = """if [[ -n $BROKEN ]]; then echo "error: Failed to activate service 'org.projectatomic.rpmostree1': timed out" >&2; exit 1; fi
if [[ $1 == kargs ]]; then echo "$*" >>"$SEEN"; [[ $KARGS != 77 ]] || echo "No changes."; [[ $KARGS != 1 ]] || echo "error: Transaction in progress" >&2; exit ${KARGS:-0}; fi
cat "$STATUS" """


@pytest.fixture
def ujust(tmp_path):
    """`ujust(words, input=, NAME=value)`: (exit code, all output) of the real recipe."""
    folder = tmp_path / "bin"
    folder.mkdir()
    programs = {"tgos": 'printf "TGOS"; printf " <%s>" "$@"; echo; exit ${TGOS_RC:-0}', "helper": 'echo "HELPER $*"', "pkexec": PKEXEC, "rpm-ostree": RPM_OSTREE,
                "bootc": '[[ -z $SWITCH ]] || { echo "error: the switch failed" >&2; exit "$SWITCH"; }',
                "curl": 'echo "curl: ($CURL) a reason" >&2; exit "$CURL"', "sudo": 'echo "SUDO $*"'}
    for name, text in programs.items():
        (folder / name).write_text(f"#!/bin/bash\n{text}\n")
        (folder / name).chmod(0o755)
    (tmp_path / "info.json").write_text(json.dumps({"variant": "desktop", "tgos_version": "0.1.10"}))
    (tmp_path / "kargs.toml").write_text("kargs = [\n" + "".join(f'  "a{i}=1",\n' for i in range(9)) + "]\n")
    ref = "ostree-image-signed:docker://" + json.loads((REPO / "data/update-source.json").read_text())["desktop"] + ":stable"

    def deployment(version, digit, booted):
        return {"version": version, "container-image-reference": ref, "container-image-reference-digest": "sha256:" + digit * 64, "booted": booted, "staged": False, "pinned": False,
                "checksum": digit * 64, "serial": 0, "osname": "default", "timestamp": 1797000000}
    (tmp_path / "status.json").write_text(json.dumps({"deployments": [deployment(NEW, "a", True), deployment(OLD, "b", False)], "transaction": None}))
    text = JUST.read_text(encoding="utf-8")
    for path, here in (("/usr/bin/tgos", folder / "tgos"), ("/usr/libexec/tgos/tgos-failed-updates", folder / "helper"), ("/usr/share/tgos/image-info.json", tmp_path / "info.json"),
                       ("/usr/lib/tgos/data/update-source.json", REPO / "data/update-source.json"), ("/usr/lib/bootc/kargs.d/10-tgos-protected.toml", tmp_path / "kargs.toml")):
        assert path in text
        text = text.replace(path, str(here))
    (tmp_path / "justfile").write_text(text)

    def run(*words, input="", **env):
        r = subprocess.run(["just", "--justfile", str(tmp_path / "justfile"), *words], input=input, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60,
                           env={**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", "STATUS": str(tmp_path / "status.json"), "SEEN": str(tmp_path / "seen"), **env})
        assert "error: recipe" not in r.stdout.lower() and "error: Recipe" not in r.stdout, r.stdout                                 # just's own words
        return r.returncode, r.stdout
    run.seen = tmp_path / "seen"
    return run


@needs_just
@pytest.mark.parametrize("words, gives", [(["tgos-why", "arc", "raiders"], "<why> <--> <arc raiders>"), (["tgos-why", "notices", "off"], "<why> <--notices> <off>"),
                                          (["tgos-why", "don't", "$(id)", '"x"'], """<why> <--> <don't $(id) "x">"""), (["tgos-games", "rust"], "<games> <--find=rust>"),
                                          (["tgos-games", "arc", "raiders"], "<games> <--find=arc raiders>"), (["tgos-games", "--json"], "<games> <--find=--json>")])
def test_a_games_name_may_have_several_words(ujust, words, gives):
    assert ujust(*words) == (0, f"TGOS {gives}\n")


@needs_just
@pytest.mark.parametrize("words, code", [(["tgos-status"], 1), (["tgos-status"], 3), (["tgos-games"], 1), (["tgos-why", "rust"], 1)])
def test_an_answer_is_no_failure(ujust, words, code):
    assert ujust(*words, TGOS_RC=str(code))[0] == 0


@needs_just
@pytest.mark.parametrize("words", [["tgos-status"], ["tgos-games"], ["tgos-why"], ["tgos-mode", "general"]])
def test_an_error_keeps_its_code(ujust, words):
    assert ujust(*words, TGOS_RC="2")[0] == 2


@needs_just
@pytest.mark.parametrize("words, left", [(["tgos-status"], "this PC wasn't checked."), (["tgos-mode", "general"], "nothing was changed."), (["tgos-restore-parameters"], "nothing was changed."),
                                         (["tgos-updates"], "nothing was changed."), (["tgos-updates", "nvidia"], "nothing was changed.")])
def test_a_password_that_was_not_given_is_told_as_that(ujust, words, left):
    code, out = ujust(*words, **CLOSED)
    assert code == 126 and out.endswith(f"You closed the password window, so {left}\n") and "internet" not in out
    code, out = ujust(*words, **REFUSED)
    assert code == 127 and out.endswith(f"The system didn't allow it, so {left} It needs the password of an administrator on this PC.\n") and "internet" not in out


@needs_just
@pytest.mark.parametrize("word, mode_", [("general", "general"), ("General", "general"), ("PROTECTED", "protected")])
def test_a_mode_in_any_letters(ujust, word, mode_):
    code, out = ujust("tgos-mode", word)
    assert code == 0 and f"TGOS <mode> <{mode_}> <--reboot>" in out


@needs_just
@pytest.mark.parametrize("word", ["generel", "gaming", "--help", "'; id; '", "$(id)"])
def test_a_mistyped_mode_asks_for_no_password(ujust, word):
    code, out = ujust("tgos-mode", word)
    assert (code, out) == (2, f"There's no mode called '{word}'. Use: ujust tgos-mode protected, or: ujust tgos-mode general\n")


@needs_just
@pytest.mark.parametrize("words", [["tgos-mode"], ["tgos-mode", "status"]])
def test_the_mode_alone_needs_no_password(ujust, words):
    code, out = ujust(*words)
    assert code == 0 and out.startswith("TGOS <mode> <status>\n") and "PASSWORD" not in out and "ujust tgos-mode protected" in out


@needs_just
def test_restore_parameters_says_what_it_did(ujust):
    code, out = ujust("tgos-restore-parameters")
    assert code == 0 and out.endswith("The protection settings are back. Restart the PC now, then check with: ujust tgos-status\n")
    assert ujust.seen.read_text().split() == ["kargs", "--unchanged-exit-77", *(f"--append-if-missing=a{i}=1" for i in range(9))]
    code, out = ujust("tgos-restore-parameters", KARGS="77")
    assert code == 0 and "No protection setting is missing, so nothing was changed." in out and "Restart the PC now" not in out
    code, out = ujust("tgos-restore-parameters", KARGS="1")
    assert code == 1 and out.endswith("Nothing was changed. The message above says why. Try again in a minute.\n") and "are back" not in out


@needs_just
def test_hold_says_what_goes_and_names_the_way_back(ujust):
    code, out = ujust("tgos-updates", "hold", input="n\n")
    assert code == 1 and out.endswith("n\nNothing changed.\n") and "PASSWORD" not in out
    assert "This keeps TGOS 0.1.10 and stops all updates." in out and "Answer no and run: ujust tgos-updates back." in out
    told = [line for line in out.splitlines() if OLD in line]                      # one sentence about the older version, not two that contradict each other
    assert len(told) == 1 and told[0].startswith("The next restart may remove: "), out
    assert ujust("tgos-updates", "hold")[1].endswith("Nothing changed.\n")          # no answer at all is a no


@needs_just
@pytest.mark.parametrize("words", [["tgos-updates"], ["tgos-updates", "hold"], ["tgos-updates", "nvidia"]])
def test_an_rpm_ostree_that_does_not_answer(ujust, words):
    code, out = ujust(*words, BROKEN="1")
    assert code == 1 and "so nothing was changed. Try again in a minute." in out and "PASSWORD" not in out


@needs_just
def test_a_switch_that_failed_names_the_usual_reasons(ujust):
    code, out = ujust("tgos-updates", "nvidia", SWITCH="1")
    assert code == 1 and "Nothing changed. The message above says why." in out and "no internet connection" in out and "Restart the computer now" not in out


@needs_just
@pytest.mark.parametrize("recipe", ["install-epic-games-launcher", "install-eac-helper"])
def test_a_download_that_failed(ujust, tmp_path, recipe):
    code, out = ujust(recipe, input="y\n", CURL="6")
    assert code == 1 and out.endswith("The download didn't work, so nothing was installed. The message above says why. Most often it's the internet connection. Check it and run this again.\n")
    code, out = ujust(recipe, input="y\n", CURL="23")                              # curl's number for a file that couldn't be written
    assert code == 1 and "There wasn't enough room to save the file" in out and "internet" not in out
    assert ("Restart the PC, then run this again." if recipe == "install-eac-helper" else "Delete something big, a game for example, then run this again.") in out      # the first goes to /tmp, which is memory
    code, out = ujust(recipe, input="y\n", CURL="22")
    assert code == 1 and out.endswith("Epic's server didn't hand out the file, so nothing was installed. Try again later.\n") and "SUDO" not in out
    assert [p for p in (tmp_path / "home").rglob("*") if p.is_file()] == []
    assert ujust(recipe, CURL="6")[0] == 0 and "curl:" not in ujust(recipe, CURL="6")[1]      # no answer is a no


@needs_just
def test_the_launcher_where_nothing_can_be_written(ujust, tmp_path):
    (tmp_path / "home/Applications").write_text("a file where the folder should be")
    code, out = ujust("install-epic-games-launcher", input="y\n", CURL="0")
    assert code != 0 and out.endswith("This stopped before it was done. The message above says why.\n")


def test_no_failed_recipe_is_told_in_the_words_of_just():
    """With [no-exit-message] just's line "error: recipe ... failed" is gone. Without it a player who answers no reads that something failed."""
    text = JUST.read_text(encoding="utf-8")
    for name in ("tgos-status", "tgos-games", "tgos-why", "tgos-mode", "tgos-restore-parameters", "tgos-updates", "install-epic-games-launcher", "install-eac-helper"):
        assert re.search(rf"^\[no-exit-message\]\n(?:\[.*\]\n)*{name}\b[^\n]*:$", text, re.M), name
