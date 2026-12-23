"""tools/base-news.py: is there a newer Bazzite than the pinned base (E-549)?"""
import datetime
import http.client
import importlib.util
import io
import json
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
                answer.headers = {"Docker-Content-Digest": PINNED if image == "now" else f"sha256:{image}"}
                return answer
            if not labels:
                return Answer(b'{"config": {"Labels": null}}')
            version, made, kernel = IMAGES[name]
            return Answer(json.dumps({"config": {"Labels": {"org.opencontainers.image.version": version, "org.opencontainers.image.created": made, "ostree.linux": kernel}}}).encode())
    return Fake


PINNED = "sha256:" + "a" * 64


@pytest.fixture
def ask(monkeypatch, capsys):
    monkeypatch.setattr(bn.base, "pinned", lambda variant: ("ublue-os/bazzite" + "-nvidia-open" * (variant == "nvidia"), PINNED))

    def run(stable, *words, **more):
        monkeypatch.setattr(bn.base, "Registry", registry(stable, **more))
        code = bn.main(list(words), NOW)
        out = capsys.readouterr()
        return code, out.out, out.err
    return run


def test_the_pinned_base_is_the_newest(ask):
    code, said, _ = ask("now")
    assert code == 0 and said.count("(kernel 7.3.9-ogc1.1.fc45.x86_64, 7 days old), which is `stable` today") == 2 and [line.split(":")[0] for line in said.splitlines()] == ["desktop", "nvidia"]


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
    assert code == 1 and said.count("NEWER: 45.20261228 (kernel 7.3.10-ogc1.1.fc45.x86_64, 0 days old), sha256:new") == 2
    assert said.count('its kernel repairs 2 published flaws: 1 in the group "programs", 1 in the group "devices that somebody plugs in, and radios", 0 in the group "other drivers"') == 2
    code, said, _ = ask("new")
    assert code == 1 and "repairs" not in said


def test_the_same_kernel_and_an_older_image(ask, tmp_path):
    code, said, _ = ask("rebuilt", "--records", str(tmp_path))
    assert code == 1 and "another build of the same version" in said and "repairs" not in said
    code, said, _ = ask("packages")
    assert code == 1 and "the kernel is the same; other packages can still bring repairs" in said
    code, said, _ = ask("old")
    assert code == 1 and "`stable` names an older image today: 45.20261214" in said and "NEWER" not in said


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
