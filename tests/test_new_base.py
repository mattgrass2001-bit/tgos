"""tools/new-base.py: a newer Bazzite under TGOS in one step (D-342). The registry and the tools that read the images are stand-ins here; the whole step was run once against the real images
(evidence/fixes/kernel-in-time/)."""
import datetime
import importlib.util
import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("new_base", REPO / "tools/new-base.py")
nb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nb)

OLD, NEW = "7.3.9-ogc1.1.fc45.x86_64", "7.3.11-ogc1.1.fc45.x86_64"
REPOS = {"desktop": "ublue-os/bazzite", "nvidia": "ublue-os/bazzite-nvidia-open"}


def image(variant, digit, version="45.20261228", day=28, kernel=NEW):
    return {"digest": "sha256:" + digit * 64, "version": version, "made": datetime.datetime(2026, 12, day, 4, tzinfo=datetime.UTC), "kernel": kernel, "repo": REPOS[variant]}


def pair(**more):
    return {"desktop": image("desktop", "c", **more), "nvidia": image("nvidia", "d", **more)}


PINNED = {v: image(v, digit, "45.20261221", 21, OLD) for v, digit in (("desktop", "a"), ("nvidia", "b"))}


@pytest.mark.parametrize("today, says", [
    (pair(), ""), (pair(kernel=OLD), ""), (pair(kernel="7.4-ogc1.1.fc45.x86_64"), ""),
    (pair() | {"nvidia": image("nvidia", "d", kernel=OLD)}, "not the same Bazzite today"), (pair() | {"nvidia": image("nvidia", "d", version="45.20261227")}, "not the same Bazzite today"),
    (pair(day=20), "older than the pinned one (desktop, nvidia)"), (pair(day=21), "older than"), (pair(kernel="7.3.6-ogc4.1.fc45.x86_64"), "older than"), (pair() | {"nvidia": image("nvidia", "d", day=20)}, "older than the pinned one (nvidia)"),
], ids=["a newer one", "the same kernel", "the next series", "one edition has another kernel", "one edition is behind", "an older image", "as old", "an older kernel", "one edition is older"])
def test_only_a_newer_base_that_is_the_same_for_both_editions(today, says):
    why = nb.refusal(PINNED, today)
    assert says in why and bool(why) == bool(says)


def test_the_digests_stand_in_the_one_place():
    text = (REPO / "lab/bases.sh").read_text()
    changed = nb.with_bases(text, pair())
    assert f"\nDESKTOP_BASE=ghcr.io/ublue-os/bazzite@sha256:{'c' * 64}\n" in changed and f'\nNVIDIA_BASE="${{NVIDIA_BASE:-ghcr.io/ublue-os/bazzite-nvidia-open@sha256:{"d" * 64}}}"\n' in changed
    assert "(Bazzite 45.20261228, kernel 7.3.11-ogc1.1.)" in changed and nb.with_bases(changed, pair()) == changed
    differ = [(a, b) for a, b in zip(text.splitlines(), changed.splitlines(), strict=True) if a != b]
    assert len(differ) == 3 and all(re.sub(r"sha256:[0-9a-f]+|\(Bazzite.*\)", "", a) == re.sub(r"sha256:[0-9a-f]+|\(Bazzite.*\)", "", b) for a, b in differ)
    for broken in (text.replace("\nDESKTOP_BASE=", "\nOTHER="), text.replace("(Bazzite", "(B"), text.replace("ublue-os/bazzite-nvidia-open@", "ublue-os/other@")):
        with pytest.raises(ValueError):
            nb.with_bases(broken, pair())


def test_an_earlier_base_of_the_same_version_goes_and_a_published_one_stays():
    entry = lambda releases, base, published=(): {"releases": releases, "base": base, "published_images": list(published)}
    entries = [entry(["0.9.0"], "old"), entry(["0.9.0"], "new"), entry(["0.9.0"], "old", ["ghcr.io/x"]), entry(["0.1.10"], "old"), entry(["0.1.10", "0.9.0"], "old")]
    lst = {"entries": list(entries)}
    assert nb.without_earlier(lst, "0.9.0", {"new"}) == 1 and lst["entries"] == entries[1:]


def test_the_lines_for_the_lab():
    lines = nb.requests("0.1.10", pair())
    assert lines == ["bases compare-bases 0.1.10"] + [f"sweep-7.3.11-{m}-{i} sweep {'c' * 64} {m} {i} 2" for m in ("intel", "amd") for i in (1, 2)]
    known = (REPO / "lab/github/run.sh").read_text()
    assert "compare-bases VERSION" in known and "sweep DIGEST intel|amd I N" in known


@pytest.fixture
def checkout(monkeypatch, tmp_path):
    """A checkout with the files that the step changes; `run` writes down what it would start, and the tables come as empty files."""
    for name in ("lab/bases.sh", "data/reference/boot-files.json", "release/tested-images.json"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text((REPO / name).read_text())
    (tmp_path / "fixtures").mkdir()
    monkeypatch.setattr(nb, "REPO", tmp_path)
    monkeypatch.setattr(nb, "BASES", tmp_path / "lab/bases.sh")
    monkeypatch.setattr(nb, "FIXTURES", tmp_path / "fixtures")
    monkeypatch.setattr(nb, "newest", lambda tag: (PINNED, pair()))
    started = []
    monkeypatch.setattr(nb, "run", lambda *command: started.append([str(c).removeprefix(f"{tmp_path}/") for c in command[2:]]))
    return started


def test_the_whole_step(checkout, capsys, tmp_path):
    assert nb.main(["0.9.0", "--records", "/records", "--keep", str(tmp_path / "kernel")]) == 0
    desktop, nvidia = (f"ghcr.io/{REPOS[v]}@sha256:{d * 64}" for v, d in (("desktop", "c"), ("nvidia", "d")))
    assert checkout[:4] == [[f"tools/{tool}", "add", "--image", name, "--release", "0.9.0", *more] for name, ref in (("tgos", desktop), ("tgos-nvidia", nvidia))
                            for tool, more in (("bootfiles.py", ["--base", ref, "--registry", ref]), ("kernelmodules.py", [ref]))]
    assert [c[1] for c in checkout[4:8]] == ["fetch", "unpack", "early", "initcalls"] and checkout[4][2:] == ["kernel", desktop]
    assert checkout[6][3:] == [f"fixtures/early-words-{NEW}.tsv", NEW, "the base ghcr.io/ublue-os/bazzite@sha256:cccccccccccc"] and checkout[7][3] == f"fixtures/initcalls-{NEW}.tsv"
    assert checkout[8] == ["tools/kernel-fixes.py", "--records", "/records"] and len(checkout) == 9
    said = capsys.readouterr().out
    assert f"Bazzite 45.20261221 with {OLD} -> 45.20261228 with {NEW}" in said and "sweep-7.3.11-amd-2 sweep" in said and "tools/kernel-fixes.py, with" not in said
    assert "c" * 64 in (tmp_path / "lab/bases.sh").read_text()


def test_a_kernel_that_was_examined_already_needs_no_second_sweep(checkout, capsys, tmp_path):
    for kind in ("early-words", "initcalls", "param-effects"):
        (tmp_path / f"fixtures/{kind}-{NEW}.tsv").touch()
    assert nb.main(["0.9.0"]) == 0 and len(checkout) == 4
    said = capsys.readouterr().out
    assert "compare-bases" in said and "sweep" not in said and "tools/kernel-fixes.py, with a clone" in said


@pytest.mark.parametrize("newest, code, says", [
    (lambda tag: (PINNED, PINNED), 1, "nothing to do"), (lambda tag: (PINNED, pair(day=20)), 2, "older than the pinned one"), (lambda tag: 1 / 0, 2, "ZeroDivisionError")], ids=["nothing newer", "an older one", "no answer"])
def test_nothing_is_changed_without_a_new_base(checkout, monkeypatch, capsys, tmp_path, newest, code, says):
    monkeypatch.setattr(nb, "newest", newest)
    before = (tmp_path / "lab/bases.sh").read_text()
    assert nb.main(["0.9.0"]) == code and not checkout and (tmp_path / "lab/bases.sh").read_text() == before
    out = capsys.readouterr()
    assert says in out.out + out.err


@pytest.mark.parametrize("version", ["0.1.9", "0.9", "v0.9.0", "next"])
def test_a_version_that_is_out_keeps_its_base(checkout, capsys, version):
    with pytest.raises(SystemExit) as e:
        nb.main([version])
    assert e.value.code == 2 and not checkout


def test_what_the_registry_says_is_asked_for_both_editions(monkeypatch):
    asked = []
    monkeypatch.setattr(nb.news.base, "Registry", lambda repo: repo)
    monkeypatch.setattr(nb.news, "about", lambda registry, name: asked.append((registry, name)) or {"digest": name})
    pinned, today = nb.newest("testing")
    assert [r for r, _ in asked] == [REPOS["desktop"]] * 2 + [REPOS["nvidia"]] * 2 and [n for _, n in asked][1::2] == ["testing"] * 2
    assert today["nvidia"] == {"digest": "testing", "repo": REPOS["nvidia"]} and pinned["desktop"]["digest"] == nb.news.base.pinned("desktop")[1]
