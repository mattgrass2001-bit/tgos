"""An administrator's account without a password (KI-07, tgos.status.accounts): `tgos status` and the dashboard say it in one line. It never changes a verdict, a notice or an exit code, and no name
leaves the check. UNIT: made-up /etc folders."""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from test_command_line import last, status  # noqa: F401  (the fixture `status`)
from test_dashboard_simple import hides_nothing, judged, model, pc
from tgos.dashboard import notice, simple as S
from tgos.dashboard.helper import build_snapshot
from tgos.status import accounts

HASH = "$y$j9T$abc$def"
LOOK = accounts.admin_without_password                 # the fixture `status` puts an answer in its place


def etc(tmp_path, *people, wheel="anna", primary="1001", shell="/bin/bash", shadow=HASH, field="x"):
    (tmp_path / "passwd").write_text(f"root:x:0:0:root:/root:/bin/bash\nanna:{field}:1001:{primary}::/var/home/anna:{shell}\nben:x:1002:1002::/var/home/ben:/bin/bash\n")
    (tmp_path / "group").write_text(f"root:x:0:\nwheel:x:10:{wheel}\nanna:x:1001:\nben:x:1002:\n")
    (tmp_path / "shadow").write_text(f"root:!locked::0:99999:7:::\nanna:{shadow}:20811::99999:7:::\nben:{HASH}:20811::99999:7:::\n")
    return tmp_path


@pytest.mark.parametrize("pc_has, answer", [
    ({"shadow": ""}, True),
    ({"shadow": "", "wheel": "ben,anna"}, True),
    ({"shadow": "", "wheel": "", "primary": "10"}, True),                      # wheel as the account's own group
    ({"field": ""}, True),                                                     # no "x" there: nobody looks into /etc/shadow
    ({}, False),
    ({"shadow": "!"}, False), ({"shadow": "!!"}, False), ({"shadow": "*"}, False), ({"shadow": "!" + HASH}, False),
    ({"shadow": "", "wheel": "ben"}, False), ({"shadow": "", "wheel": "ben,annabel"}, False),
    ({"shadow": "", "shell": "/usr/sbin/nologin"}, False), ({"shadow": "", "shell": "/bin/false"}, False)])
def test_who_counts(tmp_path, pc_has, answer):
    assert accounts.admin_without_password(etc(tmp_path, **pc_has)) is answer


def test_what_cannot_be_read_is_unknown(tmp_path):
    folder = etc(tmp_path, shadow="")
    (folder / "group").write_text("root:x:0:\n")
    assert accounts.admin_without_password(folder) is None                     # no wheel
    for name in ("shadow", "group", "passwd"):
        folder = etc(tmp_path, shadow="")
        (folder / name).unlink()
        assert accounts.admin_without_password(folder) is None, name
        (folder / name).mkdir()                                                # a file that gives an error; root may read every mode
        assert accounts.admin_without_password(folder) is None, name
        (folder / name).rmdir()


def test_odd_lines_break_nothing(tmp_path):
    folder = etc(tmp_path, shadow="")
    for name in ("passwd", "shadow", "group"):
        with open(folder / name, "ab") as f:
            f.write(b"\n\n:\nwheel\n+::::::\n\xff\xfe:\n")
    assert accounts.admin_without_password(folder) is True


@pytest.mark.parametrize("answer", [True, False, None])
def test_the_terminal_and_the_json(status, monkeypatch, answer):  # noqa: F811
    for changed in ({}, {"SB_1": "fail"}):
        monkeypatch.setattr(accounts, "admin_without_password", lambda: False)
        rc, plain = status(**changed)
        before = json.loads(status("--json", **changed)[1])
        monkeypatch.setattr(accounts, "admin_without_password", lambda: answer)
        rc2, out = status(**changed)
        assert rc2 == rc and last(out) == last(plain) and out.count(accounts.TITLE) == (answer is True) and ("run `passwd`" in out) == (answer is True)
        after = json.loads(status("--json", **changed)[1])
        assert after.pop("admin_without_password") is answer and before.pop("admin_without_password") is False and after == before
        assert notice.notice_for(after | {"admin_without_password": answer}) == notice.notice_for(before)                  # the notice at the login


def test_the_snapshot_everybody_can_read_has_no_name(status, tmp_path, monkeypatch):  # noqa: F811
    folder = etc(tmp_path, shadow="")
    monkeypatch.setattr(accounts, "admin_without_password", lambda: LOOK(folder))
    status("--json")                                                           # its checks stand in for the real ones
    doc = build_snapshot()
    assert doc["admin_without_password"] is True and "anna" not in json.dumps(doc)


def test_both_views_show_one_line():
    m = model(pc() | {"admin_without_password": True})
    said, = [n for n in m.notices if n.kind == "account"]
    assert said.level == "warning" and said.text == f"{accounts.TITLE}. {accounts.MEANS} Log in to that account, open Konsole, run passwd and choose a password."
    v = hides_nothing(m)
    line, = v.attention
    assert (line.look, line.title, line.text, line.code) == ("warn", accounts.TITLE, accounts.MEANS, "") and "run `passwd`" in line.do and S.KONSOLE_HELP in v.help
    assert v.look == "pass" and v.title == "This PC meets the security requirements" and v.text.endswith("1 thing needs your attention: see below.")


@pytest.mark.parametrize("answer", [False, None, "yes", 1, [True], "missing"])
def test_no_line_without_a_clear_yes(answer):
    st = pc() if answer == "missing" else pc() | {"admin_without_password": answer}
    m = model(st)
    assert not [n for n in m.notices if n.kind == "account"] and S.build(m) == S.build(model(pc()))


def test_the_verdict_and_every_other_word_stay():
    for change in ({"SB-1": "fail"}, {"SB-1": "fail", "IO-1": "fail"}, {"K-5": "unknown"}):
        st = judged(pc(), change)
        with_it, without = model(st | {"admin_without_password": True}), model(st)
        a, b = hides_nothing(with_it), S.build(without)
        assert dataclasses.asdict(with_it.verdict) == dataclasses.asdict(without.verdict)
        assert (a.look, a.title, a.text, a.button, a.parts, a.notes) == (b.look, b.title, b.text, b.button, b.parts, b.notes)
        assert a.attention[:-1] == b.attention and a.attention[-1].title == accounts.TITLE           # below what the checks found


def test_a_verifier_never_hears_of_it():
    """The evidence is made of the collectors' answers, and this one isn't among them: only `tgos status` asks for it."""
    src = Path(accounts.__file__).resolve().parents[1]
    users = {str(p.relative_to(src)) for p in src.rglob("*.py") if "admin_without_password" in p.read_text()}
    assert users == {"cli.py", "dashboard/model.py", "status/accounts.py"}
    assert (src / "cli.py").read_text().count("admin_without_password()") == 1
