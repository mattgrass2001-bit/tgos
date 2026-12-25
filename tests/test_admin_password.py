"""An administrator's account without a password (KI-07, tgos.status.accounts): `tgos status` and the dashboard say it in one line. It never changes a verdict, a notice or an exit code, and no name
leaves the check. UNIT: made-up /etc folders."""
from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from test_command_line import last, status  # noqa: F401  (the fixture `status`)
from test_dashboard_simple import hides_nothing, judged, model, pc
from tgos.dashboard import helper, simple as S, sources
from tgos.status import accounts

HASH = "$y$j9T$abc$def"
LOOK = accounts.without_password                 # the fixture `status` puts an answer in its place


def etc(tmp_path, *people, root="!locked", wheel="anna", primary="1001", shell="/bin/bash", shadow=HASH, field="x"):
    (tmp_path / "passwd").write_text(f"root:x:0:0:root:/root:/bin/bash\nanna:{field}:1001:{primary}::/var/home/anna:{shell}\nben:x:1002:1002::/var/home/ben:/bin/bash\n")
    (tmp_path / "group").write_text(f"root:x:0:\nwheel:x:10:{wheel}\nanna:x:1001:\nben:x:1002:\n")
    (tmp_path / "shadow").write_text(f"root:{root}::0:99999:7:::\nanna:{shadow}:20811::99999:7:::\nben:{HASH}:20811::99999:7:::\n")
    return tmp_path


@pytest.mark.parametrize("pc_has, answer", [
    ({"shadow": ""}, accounts.ADMIN),
    ({"shadow": "", "wheel": "ben,anna"}, accounts.ADMIN),
    ({"shadow": "", "wheel": "", "primary": "10"}, accounts.ADMIN),                      # wheel as the account's own group
    ({"field": ""}, accounts.ADMIN),                                                     # no "x" there: nobody looks into /etc/shadow
    ({}, ""),
    ({"shadow": "!"}, ""), ({"shadow": "!!"}, ""), ({"shadow": "*"}, ""), ({"shadow": "!" + HASH}, ""),
    ({"shadow": "", "wheel": "ben"}, ""), ({"shadow": "", "wheel": "ben,annabel"}, ""),
    ({"shadow": "", "shell": "/usr/sbin/nologin"}, ""), ({"shadow": "", "shell": "/bin/false"}, ""),
    ({"root": ""}, accounts.ROOT), ({"root": "", "shadow": ""}, accounts.ROOT), ({"root": "*"}, "")])
def test_who_counts(tmp_path, pc_has, answer):
    assert accounts.without_password(etc(tmp_path, **pc_has)) == answer


def test_what_cannot_be_read_is_unknown(tmp_path):
    folder = etc(tmp_path, shadow="")
    (folder / "group").write_text("root:x:0:\n")
    assert accounts.without_password(folder) is None                     # no wheel
    for name in ("shadow", "group", "passwd"):
        folder = etc(tmp_path, shadow="")
        (folder / name).unlink()
        assert accounts.without_password(folder) is None, name
        (folder / name).mkdir()                                                # a file that gives an error; root may read every mode
        assert accounts.without_password(folder) is None, name
        (folder / name).rmdir()


def test_odd_lines_break_nothing(tmp_path):
    folder = etc(tmp_path, shadow="")
    for name in ("passwd", "shadow", "group"):
        with open(folder / name, "ab") as f:
            f.write(b"\n\n:\nwheel\n+::::::\n\xff\xfe:\n")
    assert accounts.without_password(folder) == accounts.ADMIN


@pytest.mark.parametrize("who", [accounts.ADMIN, accounts.ROOT, "", None])
def test_the_terminal_says_it_and_the_json_does_not(status, monkeypatch, who):  # noqa: F811
    """People put what `tgos status --json` prints into a public report."""
    for changed in ({}, {"SB_1": "fail"}):
        monkeypatch.setattr(accounts, "without_password", lambda: "")
        rc, plain = status(**changed)
        before = status("--json", **changed)
        monkeypatch.setattr(accounts, "without_password", lambda: who)
        rc2, out = status(**changed)
        assert rc2 == rc and last(out) == last(plain) and out.count("has no password") == bool(who) and (not who or f"Accounts: {accounts.ADVICE[who][0]}. {accounts.MEANS} {accounts.ADVICE[who][1]}\n" in out)
        assert status("--json", **changed) == before and "password" not in before[1]


def test_only_administrators_can_read_what_the_helper_saves(status, tmp_path, monkeypatch):  # noqa: F811
    """The snapshot is for everybody and doesn't have it; the file beside it is wheel's, has no name in it, and is made anew with each check. Without such a file the check itself goes on."""
    (tmp_path / "etc").mkdir()
    folder, groups = etc(tmp_path / "etc", shadow=""), []
    monkeypatch.setattr(accounts, "without_password", lambda: LOOK(folder))
    monkeypatch.setattr(helper.grp, "getgrnam", lambda name: SimpleNamespace(gr_gid={"wheel": 10}[name]))
    monkeypatch.setattr(helper.os, "chown", lambda path, uid, gid: groups.append((uid, gid)))
    status("--json")                                                           # its checks stand in for the real ones
    out = tmp_path / "run/status.json"
    helper.write_snapshot(out)
    saved = out.with_name(sources.ACCOUNTS.name)
    assert json.loads(saved.read_text()) == {"without_password": accounts.ADMIN} and saved.stat().st_mode & 0o777 == 0o640 and groups == [(-1, 10)]
    assert out.stat().st_mode & 0o777 == 0o644 and "password" not in out.read_text()
    etc(folder)
    helper.write_snapshot(out)
    assert json.loads(saved.read_text()) == {"without_password": ""}
    monkeypatch.setattr(helper.grp, "getgrnam", lambda name: {}[name])
    out.unlink()
    helper.write_snapshot(out)
    assert out.exists() and not list(out.parent.glob(".accounts*"))


@pytest.mark.parametrize("source, seen", [("helper", accounts.ADMIN), ("pkexec", accounts.ADMIN), ("file", None), ("testing", None)])
def test_the_dashboard_reads_it_for_this_pc_alone(tmp_path, monkeypatch, source, seen):
    """And without a word when it may not: an account that is no administrator's."""
    saved = tmp_path / "accounts.json"
    saved.write_text('{"without_password": "admin"}')
    monkeypatch.setattr(sources, "ACCOUNTS", saved)
    monkeypatch.setattr(sources, "_not_root_only", lambda st: None)
    monkeypatch.setattr(sources, "STATUS_SNAPSHOT", tmp_path / "status.json")
    (tmp_path / "status.json").write_text("{}")
    monkeypatch.setenv(sources.TESTING_RUN_DIR_ENV, str(tmp_path))
    how = {"helper": {}, "pkexec": {"status_override": {}}, "file": {"status_file": str(tmp_path / "status.json")}, "testing": {"env_run_dir": True}}[source]
    inp = sources.gather(read_library=False, **how)
    assert (inp.status_source, inp.without_password) == (source, seen)
    monkeypatch.setattr(sources, "read_root_json", lambda path: (None, f"{path} is not readable by this user", "") if path == saved else ({}, "", ""))
    inp = sources.gather(read_library=False, **how)
    assert inp.without_password is None and not [n for n in inp.source_notes if "accounts" in n]


@pytest.mark.parametrize("who, command", [(accounts.ADMIN, "`passwd`"), (accounts.ROOT, "`sudo passwd -l root`")])
def test_both_views_show_one_line(who, command):
    m = model(pc(), without_password=who)
    said, = [n for n in m.notices if n.kind.startswith("account")]
    title, do = accounts.ADVICE[who]
    assert said.level == "warning" and said.text == f"{title}. {accounts.MEANS} {do} Then use Refresh.".replace("`", "")
    v = hides_nothing(m)
    line, = v.attention
    assert (line.look, line.title, line.text, line.code) == ("warn", title, accounts.MEANS, "") and f"run {command}" in line.do and line.do.endswith(f'Then press "{S.AGAIN}".') and S.TERMINAL_HELP in v.help
    assert v.look == "pass" and v.title == "This PC meets the security requirements" and v.text.endswith("1 thing needs your attention: see below.")


@pytest.mark.parametrize("answer", ["", None, "yes", 1, True, ["admin"], {"a": 1}])
def test_no_line_without_a_clear_word(answer):
    m = model(pc(), without_password=answer)
    assert not [n for n in m.notices if n.kind.startswith("account")] and S.build(m) == S.build(model(pc()))
    assert not [n for n in model(None, "none", without_password="admin").notices if n.kind.startswith("account")]


def test_the_verdict_and_every_other_word_stay():
    for change in ({"SB-1": "fail"}, {"SB-1": "fail", "IO-1": "fail"}, {"K-5": "unknown"}):
        st = judged(pc(), change)
        with_it, without = model(st, without_password=accounts.ADMIN), model(st)
        a, b = hides_nothing(with_it), S.build(without)
        assert dataclasses.asdict(with_it.verdict) == dataclasses.asdict(without.verdict)
        assert (a.look, a.title, a.text, a.button, a.parts, a.notes) == (b.look, b.title, b.text, b.button, b.parts, b.notes)
        assert a.attention[:-1] == b.attention and a.attention[-1].title == accounts.ADVICE[accounts.ADMIN][0]           # below what the checks found


def test_a_verifier_never_hears_of_it():
    """The evidence is made of the collectors' answers, and this one isn't among them: only `tgos status` and the dashboard's helper ask for it."""
    src = Path(accounts.__file__).resolve().parents[1]
    users = {str(p.relative_to(src)) for p in src.rglob("*.py") if re.search(r"accounts\.without_password\(|import .*\bwithout_password", p.read_text())}
    assert users == {"cli.py", "dashboard/helper.py"} and (src / "cli.py").read_text().count("without_password()") == 1
