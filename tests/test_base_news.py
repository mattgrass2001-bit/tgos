"""tools/base-news.py: is there a newer Bazzite than the pinned base (E-549)?"""
import datetime
import hashlib
import http.client
import importlib.util
import io
import json
import os
import subprocess
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("base_news", Path(__file__).resolve().parents[1] / "tools/base-news.py")
bn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bn)

NOW = datetime.datetime(2026, 12, 28, 12, tzinfo=datetime.UTC)
IMAGES = {"old": ("45.20261214", "2026-12-14T04:00:00Z", "7.3.7-ogc1.1.fc45.x86_64"), "now": ("45.20261221", "2026-12-21T04:44:46Z", "7.3.9-ogc1.1.fc45.x86_64"), "new": ("45.20261228", "2026-12-28T04:44:46Z", "7.3.10-ogc1.1.fc45.x86_64"),
          "packages": ("45.20261222", "2026-12-22T04:44:46Z", "7.3.9-ogc1.1.fc45.x86_64"), "no zone": ("45.20261222", "2026-12-22T04:44:46", "7.3.9-ogc1.1.fc45.x86_64"),
          "rebuilt": ("45.20261222", "2026-12-22T04:44:46Z", "7.3.9-ogc2.1.fc45.x86_64")}


class Answer(io.BytesIO):
    headers: dict = {}


def digest(name: str) -> str:
    return PINNED if name == "now" else "sha256:" + hashlib.sha256(name.encode()).hexdigest()


def registry(stable: str, testing: str = "", broken: Exception | None = None, labels: bool = True):
    """The pinned digest is the image `now`; `stable` names STABLE, and `testing` the same unless said otherwise."""
    class Fake:
        def __init__(self, repo):
            assert repo.startswith("ublue-os/bazzite")

        def open(self, kind, name):
            if broken:
                raise broken
            if kind == "manifests":
                image = {"stable": stable, "testing": testing or stable}.get(name, "now")
                answer = Answer(json.dumps({"config": {"digest": image}, "layers": []}).encode())
                answer.headers = {"Docker-Content-Digest": digest(image)}
                return answer
            if not labels:
                return Answer(b'{"config": {"Labels": null}}')
            version, made, kernel = IMAGES[name]
            return Answer(json.dumps({"config": {"Labels": {"org.opencontainers.image.version": version, "org.opencontainers.image.created": made, "ostree.linux": kernel}}}).encode())
    return Fake


PINNED = "sha256:" + "a" * 64


@pytest.fixture
def ask(monkeypatch, capsys):
    monkeypatch.setattr(bn, "kernels", lambda: {(7, 3): ("7.3.11", "2026-12-23", False)})
    monkeypatch.setattr(bn.base, "pinned", lambda variant: ("ublue-os/bazzite" + "-nvidia-open" * (variant == "nvidia"), PINNED))

    def run(stable, *words, **more):
        monkeypatch.setattr(bn.base, "Registry", registry(stable, **more))
        code = bn.main(list(words), NOW)
        out = capsys.readouterr()
        return code, out.out, out.err
    return run


def test_the_pinned_base_is_the_newest(ask):
    code, said, _ = ask("now")
    assert code == 0 and said.count("(kernel 7.3.9-ogc1.1.fc45.x86_64, 7 days old), which is `stable` today") == 2 and [line.split(":")[0] for line in said.splitlines()] == [
        "desktop", "nvidia", "the kernel project's newest 7.3 is 7.3.11 of 2026-12-23; TGOS's kernel is 2 versions behind"]


def test_the_kernel_that_may_come_next(ask):
    code, said, _ = ask("now", testing="new")
    assert code == 0 and said.count("Bazzite's `testing` (45.20261228) has kernel 7.3.10-ogc1.1.fc45.x86_64") == 2


def test_a_newer_one_and_what_its_kernel_repairs(ask, tmp_path):
    def record(number, file, fixed):
        path = tmp_path / f"cve/published/2026/CVE-2026-{number}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"containers": {"cna": {"affected": [{"defaultStatus": "affected", "programFiles": [file], "versions": [{"version": fixed, "lessThanOrEqual": "7.3.*", "status": "unaffected", "versionType": "semver"}]}]}}}))
    record(1, "net/core/sock.c", "7.3.10")
    record(2, "net/ipv4/tcp.c", "7.3.9")                                        # the pinned kernel has the repair
    record(3, "drivers/hid/hid-core.c", "7.3.10")
    record(4, "drivers/net/wan/hdlc.c", "7.3.11")                               # the newer one has the flaw too
    code, said, _ = ask("new", "--records", str(tmp_path))
    assert code == 1 and said.count("NEWER: 45.20261228 (kernel 7.3.10-ogc1.1.fc45.x86_64, 0 days old), " + digest("new")) == 2
    assert said.count('its kernel repairs 2 published flaws: 1 in the group "programs", 1 in the group "devices that somebody plugs in, and radios", 0 in the group "other drivers"') == 2
    code, said, _ = ask("new")
    assert code == 1 and "repairs" not in said


def test_the_same_kernel_and_an_older_image(ask, tmp_path):
    code, said, _ = ask("rebuilt", "--records", str(tmp_path))
    assert code == 1 and "another build of the same version" in said and "repairs" not in said
    code, said, _ = ask("packages")
    assert code == 1 and "the kernel is the same; other packages can still bring repairs" in said
    code, said, _ = ask("old")
    assert code == 1 and "`stable` names an older image today: 45.20261214, " + digest("old") + "." in said and "NEWER" not in said


def test_a_base_of_the_testing_branch_is_ahead_of_stable_and_nothing_was_taken_back(ask, monkeypatch):
    """D-619: `dev` may stand on a build of `testing`. Then `stable` is older, which is no news; the day `stable` has a newer image is."""
    monkeypatch.setitem(IMAGES, "now", ("testing-45.20261221", *IMAGES["now"][1:]))
    code, said, _ = ask("old")
    assert code == 0 and "taken a version back" not in said and "NEWER" not in said
    assert said.count("a build of Bazzite's `testing` branch. `stable` is older today: 45.20261214 (kernel 7.3.7-ogc1.1.fc45.x86_64, 14 days old), " + digest("old")) == 2
    code, said, _ = ask("new")
    assert code == 1 and said.count("NEWER: 45.20261228 (kernel 7.3.10-ogc1.1.fc45.x86_64") == 2
    code, said, _ = ask("packages")
    assert code == 1 and "the kernel is the same; other packages can still bring repairs" in said


def test_without_an_answer_it_says_so(ask, tmp_path):
    for broken in (OSError("no network"), http.client.IncompleteRead(b"{"), json.JSONDecodeError("cut off", "", 0)):
        code, _, wrong = ask("now", broken=broken)
        assert code == 2 and type(broken).__name__ in wrong
    assert ask("now", labels=False)[0] == 2 and ask("no zone")[0] == 2             # not 1, which says that there is a newer one
    code, _, wrong = ask("new", "--records", str(tmp_path))
    assert code == 2 and "has no records" in wrong


def test_the_pinned_bases_are_read_from_the_one_place():
    for variant in ("desktop", "nvidia"):
        repo, digest = bn.base.pinned(variant)
        assert repo.startswith("ublue-os/bazzite") and len(digest) == 71


@pytest.mark.parametrize("ours, says", [
    ("7.3.9-ogc1.1.fc45.x86_64", "newest 7.3 is 7.3.11 of 2026-12-23; TGOS's kernel is 2 versions behind"), ("7.3.10-ogc1.1", "TGOS's kernel is 1 version behind"), ("7.3.11-ogc1.1", "TGOS's kernel is that one"), ("7.3.12-ogc1.1", "is that one"),
    ("7.3-ogc1.1", "11 versions behind"), ("6.18.70-ogc1", "newest 6.18 is 6.18.71 of 2026-12-22; TGOS's kernel is 1 version behind; the series has ended and gets no more repairs"),
    ("7.2.14-ogc1.1", "Linux 7.2, the series of TGOS's kernel, is not listed by kernel.org anymore: it gets no more repairs")])
def test_how_far_the_kernel_is_behind(ours, says):
    assert bn.upstream(ours, {(7, 3): ("7.3.11", "2026-12-23", False), (6, 18): ("6.18.71", "2026-12-22", True)}).endswith(says)


def test_the_list_of_kernel_org(monkeypatch):
    """https://www.kernel.org/releases.json as it was on 2026-12-23, shortened: neither the version that is being made nor linux-next counts."""
    listed = [{"moniker": m, "version": v, "released": {"timestamp": 1, "isodate": d}, "iseol": e} for m, v, d, e in (
        ("mainline", "7.4", "2026-12-20", False), ("stable", "7.3.11", "2026-12-23", False), ("longterm", "5.15.227", "2026-12-01", True), ("linux-next", "next-20261221", "2026-12-21", False))]
    monkeypatch.setattr(bn.urllib.request, "urlopen", lambda url, timeout: io.BytesIO(json.dumps({"releases": listed}).encode()))
    kernels = {(7, 3): ("7.3.11", "2026-12-23", False), (5, 15): ("5.15.227", "2026-12-01", True), (7, 4): ("7.4", "2026-12-20", False)}
    assert bn.kernels() == kernels and bn.upstream("7.4.0-ogc1.1", kernels) == bn.upstream("7.4-ogc1.1", kernels) == "the kernel project's newest 7.4 is 7.4 of 2026-12-20; TGOS's kernel is that one"
    for m, v, d, e in (("mainline", "7.5-rc1", "2027-01-03", False), ("stable", "7.4.1", "2026-12-29", False), ("stable", "7.4.2 @team\n\n# x", "2026-12-29", False), ("stable", "7.4.3", "soon ![x](y)", False)):
        listed.insert(0, {"moniker": m, "version": v, "released": {"timestamp": 1, "isodate": d}, "iseol": e})
    assert bn.kernels() == kernels | {(7, 4): ("7.4.1", "2026-12-29", False)}              # nothing that is not a version and a day gets into the issue


@pytest.mark.parametrize("image", [("45.1\ntouch /tmp/x #", "2026-12-28T04:44:46Z", "7.3.10-ogc1.1"), ("45.1", "2026-12-28T04:44:46Z", "7.3.10$(x)"), ("", "2026-12-28T04:44:46Z", "7.3.10"), ("45.1", "2026-12-28T04:44:46Z", "7" * 129)])
def test_a_label_that_is_no_name_is_not_passed_on(ask, monkeypatch, image):
    """tools/new-base.py writes version, kernel and digest into lab/bases.sh, which a shell reads before anybody has checked Universal Blue's signature."""
    monkeypatch.setitem(IMAGES, "odd", image)
    code, said, wrong = ask("odd")
    assert code == 2 and "is not a digest, a version and a kernel" in wrong and "NEWER" not in said


def test_a_digest_that_is_none_is_not_passed_on(ask, monkeypatch):
    monkeypatch.setattr(bn, "DIGEST", bn.re.compile("sha256:a+"))                # as if the registry's were of another form
    assert ask("now")[0] == 0 and ask("new")[0] == 2


def test_kernel_org_does_not_change_the_answer(ask, monkeypatch):
    def broken():
        raise OSError("no network")
    monkeypatch.setattr(bn, "kernels", broken)
    for stable, right in (("now", 0), ("new", 1)):
        code, said, wrong = ask(stable)
        assert code == right and "desktop: " in said and "kernel.org: OSError: no network" in wrong


SEEN, UNSEEN = ("sha256:" + c * 64 for c in "ab")
TODAY = f"desktop: built on 45.0, 9 days old. NEWER: 45.1, {SEEN}\nnvidia: built on 45.0, 9 days old. NEWER: 45.1, {UNSEEN}"
PATCH, COMMENT = "-X PATCH repos/o/r/issues/7 -f body=```text\ndesktop: ", "-X POST repos/o/r/issues/7/comments -f body=Bazzite's `stable` is another image than the last time:\n\n```text\ndesktop: "


@pytest.mark.parametrize("news, there, right, asked", [
    (0, "", 0, []), (0, "7", 0, ["-X PATCH repos/o/r/issues/7 -f state=closed -f state_reason=completed"]),
    (1, "", 0, ["-X POST repos/o/r/issues -f title=Bazzite has another stable image than the base of dev -f body=```text\ndesktop: "]),
    (1, TODAY.replace("9 days", "8 days"), 0, [PATCH]), (1, TODAY.replace(UNSEEN, SEEN), 0, [COMMENT, PATCH]), (1, None, 0, [COMMENT, PATCH]), (1, "no comment", 1, [COMMENT]), (1, "no text", 1, []),
    (2, "7", 1, None), (1, "fails", 1, []), ("broken", "7", 1, None)],
                         ids=["nothing", "it has come", "a new one", "the same a day later", "another one", "an empty text", "the comment fails", "the text cannot be read", "not found out", "GitHub does not answer",
                              "the program is broken"])
def test_the_one_issue(tmp_path, news, there, right, asked):
    """tools/base-news-issue.sh with stand-ins for the tool and for `gh`. `there` is the text of the open issue 7, "" for no open issue.

    The text of an open issue was only replaced, and GitHub sends no message about that. Nobody heard of a second newer image."""
    (tmp_path / "base-news-issue.sh").write_text((Path(__file__).resolve().parents[1] / "tools/base-news-issue.sh").read_text())
    (tmp_path / "base-news.py").write_text("def broken(:" if news == "broken" else f"print({TODAY!r}); raise SystemExit({news})")      # Python ends with 1 at a mistake in the program
    listed = [{"number": 5, "title": "Another issue"}] + [{"number": 7, "title": "Bazzite has another stable image than the base of dev"}] * (there != "")
    for name, text in (("listed", listed), ("issue", {"number": 7, "body": there})):
        (tmp_path / name).write_text(json.dumps(text))
    (tmp_path / "gh").write_text(f"""#!/bin/bash
echo "$*" >>"{tmp_path}/asked"
case "$*" in
  *state=open*) {'exit 1' if there == 'fails' else f'jq -r "$4" "{tmp_path}/listed"'} ;;
  "api repos/o/r/issues/7 "*) {'exit 1' if there == 'no text' else f'jq -r "$4" "{tmp_path}/issue"'} ;;
  *comments*) {'exit 1' if there == 'no comment' else 'true'} ;;
esac
""")
    (tmp_path / "gh").chmod(0o755)
    p = subprocess.run(["bash", tmp_path / "base-news-issue.sh"], env=os.environ | {"PATH": f"{tmp_path}:{os.environ['PATH']}", "GITHUB_REPOSITORY": "o/r"}, capture_output=True, text=True, timeout=30)
    assert p.returncode == right and ("NEWER: 45.1" in p.stdout) == (news != "broken"), p
    said = (tmp_path / "asked").read_text() if (tmp_path / "asked").exists() else ""
    calls = [part for part in said.split("api ") if part]
    assert bool(calls) == (asked is not None) and all("state=open" in c for c in calls[:1])
    changes = [c for c in calls if c.startswith("-X")]
    assert len(changes) == len(asked or []) and all(c.startswith(a) for c, a in zip(changes, asked or [])), changes
    if news == 1 and right == 0:
        assert "tools/new-base.py VERSION" in changes[-1] and all(SEEN in c and UNSEEN in c for c in changes)


def test_the_workflow_looks_at_dev_once_a_day():
    text = (Path(__file__).resolve().parents[1] / ".github/workflows/base-news.yml").read_text()
    assert 'cron: "40 5 * * *"' in text and "ref: dev" in text and "bash tools/base-news-issue.sh" in text and "contents: read" in text and "contents: write" not in text
