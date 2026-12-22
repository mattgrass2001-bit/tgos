"""E-380 / D-182 (TGOS-PRIV-1): `tgos attest` keeps one attestation key per verifier.

A signed result names the TPM by a pseudonym that differs per verifier, and the AK by its Name (`subject.ak_name`). With
one AK for every verifier, that Name was the same in the results of every verifier, so two relying parties could link a
player's results through it. The agent now keeps an AK for each verifier, under STATE/aks/<digest of the verifier>.
"""
from __future__ import annotations

import itertools
import os
import stat
import threading
import time
from pathlib import Path

import pytest

from tgos.agent import agent
from tgos.evidence import verifier_url_problem
from tgos.status import collectors

REPO = Path(__file__).resolve().parents[1]
VEC = REPO / "tests" / "vectors" / "fc45-generic"


class Tools:
    """Stands in for tpm2-tools: each tpm2_createak makes a new key, tpm2_load loads what it is given."""

    def __init__(self, fail=()):
        self.calls: list[str] = []
        self.fail = set(fail)
        self.made = itertools.count(1)

    def __call__(self, args, cwd, input_=None):
        tool = args[0]
        self.calls.append(tool)
        if tool in self.fail:
            raise agent.AgentError(f"{tool} failed")
        cwd = Path(cwd)
        if tool == "tpm2_createek":
            (cwd / "ek.pub").write_bytes(b"EKPUB")
        elif tool == "tpm2_nvread":
            raise agent.AgentError("no certificate in NV")
        elif tool == "tpm2_getekcertificate":
            raise agent.AgentError("no online certificate")
        elif tool == "tpm2_createak":
            n = next(self.made)
            (cwd / "ak.pub").write_bytes(b"AKPUB-%d" % n)
            (cwd / "ak.priv").write_bytes(b"AKPRIV-%d" % n)
        return b""


@pytest.fixture
def wired(monkeypatch, tmp_path):
    """The real `agent.attest` up to its first request, which is recorded and answered with an error."""
    state = tmp_path / "state"
    tools = Tools()
    monkeypatch.setattr(agent, "STATE", state)
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")
    monkeypatch.setattr(agent, "_run", tools)
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(collectors, "EVENTLOG", str(VEC / "eventlog.bin"))
    sent: list[tuple[str, dict]] = []

    def post(url, payload, **kw):
        sent.append((url, payload))
        raise agent.AgentError("stop after the first request")
    monkeypatch.setattr(agent, "_post", post)

    def ak_sent_to(verifier: str) -> str:
        with pytest.raises(agent.AgentError, match="stop after the first request"):
            agent.attest(verifier, save=False, allow_insecure_http=True)
        return sent[-1][1]["ak_public"]
    return state, tools, ak_sent_to


def test_each_verifier_gets_its_own_ak_and_keeps_it(wired):
    state, tools, ak_sent_to = wired
    a1 = ak_sent_to("https://a.example")
    b1 = ak_sent_to("https://b.example")
    a2 = ak_sent_to("https://a.example")
    b2 = ak_sent_to("https://b.example/")
    assert a1 != b1, "two verifiers were sent one AK"
    assert (a1, b1) == (a2, b2), "a verifier was sent a new AK at its second session"
    assert tools.calls.count("tpm2_createak") == 2
    assert len(list((state / "aks").iterdir())) == 2


@pytest.mark.parametrize("spelling", ["https://A.Example", "https://a.example:443", "https://a.example/",
                                      "https://someone@a.example", "https://a.example:443/"])
def test_one_verifier_in_another_spelling_keeps_its_ak(wired, spelling):
    _, tools, ak_sent_to = wired
    assert ak_sent_to("https://a.example") == ak_sent_to(spelling)
    assert tools.calls.count("tpm2_createak") == 1


@pytest.mark.parametrize("other", ["http://a.example", "https://a.example:8443", "https://a.example/other",
                                   "https://b.a.example", "http://127.0.0.1:9", "http://[::1]:9"])
def test_another_scheme_port_path_or_host_is_another_verifier(wired, other):
    _, tools, ak_sent_to = wired
    assert ak_sent_to("https://a.example") != ak_sent_to(other)
    assert tools.calls.count("tpm2_createak") == 2


def test_the_keys_are_kept_where_only_root_reads_them_and_not_under_the_verifiers_name(wired):
    state, _, ak_sent_to = wired
    old = os.umask(0o022)                 # Path.mkdir gives parents the umask's mode
    try:
        ak_sent_to("https://verifier-name.example/path")
    finally:
        os.umask(old)
    home = agent.ak_home("https://verifier-name.example/path")
    assert home.parent == state / "aks"
    for d in (state / "aks", home):
        assert stat.S_IMODE(d.stat().st_mode) == 0o700, d
    assert stat.S_IMODE((home / "ak.priv").stat().st_mode) == 0o600
    names = [p.relative_to(state).as_posix() for p in state.rglob("*")]
    assert not any("verifier-name" in n or "example" in n for n in names), names


def test_the_shared_ak_of_older_versions_is_neither_used_nor_removed(wired):
    state, tools, ak_sent_to = wired
    state.mkdir(mode=0o700)
    (state / "ak.pub").write_bytes(b"SHARED-AKPUB")
    (state / "ak.priv").write_bytes(b"SHARED-AKPRIV")
    import base64
    assert base64.b64decode(ak_sent_to("https://a.example")) == b"AKPUB-1"
    assert (state / "ak.pub").read_bytes() == b"SHARED-AKPUB" and (state / "ak.priv").read_bytes() == b"SHARED-AKPRIV"


def test_an_unloadable_ak_is_replaced_for_its_verifier_only(wired):
    state, tools, ak_sent_to = wired
    a1, b1 = ak_sent_to("https://a.example"), ak_sent_to("https://b.example")
    home_a = agent.ak_home("https://a.example")
    (home_a / "ak.priv").write_bytes(b"DAMAGED")
    orig = agent._run

    def run(args, cwd, input_=None):            # the damaged blob does not load; the other verifier's does
        if args[0] == "tpm2_load" and (Path(cwd) / "ak.priv").read_bytes() == b"DAMAGED":
            raise agent.AgentError("tpm2_load failed")
        return orig(args, cwd, input_)
    agent._run = run
    try:
        a2, b2 = ak_sent_to("https://a.example"), ak_sent_to("https://b.example")
    finally:
        agent._run = orig
    assert a2 != a1 and b2 == b1
    assert sorted(p.name.split("-")[0] for p in home_a.glob("ak.*.unusable-*")) == ["ak.priv.unusable",
                                                                                     "ak.pub.unusable"]
    assert not list(agent.ak_home("https://b.example").glob("*unusable*"))


def test_without_a_home_prepare_keys_keeps_the_shared_ak(monkeypatch, tmp_path):
    """lab/suite/guest/tamper_agent.py calls prepare_keys(w): it keeps the AK in STATE itself, as before."""
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")
    monkeypatch.setattr(agent, "_run", Tools())
    w = tmp_path / "w"
    w.mkdir()
    assert agent.prepare_keys(w)[2] == b"AKPUB-1"
    assert (tmp_path / "state" / "ak.pub").read_bytes() == b"AKPUB-1"
    assert not (tmp_path / "state" / "aks").exists()


@pytest.mark.parametrize("url", ["https://a.example:99999", "https://a.example:port", "https://a.example:-1"])
def test_a_verifier_url_with_a_bad_port_is_refused_before_the_tpm_is_used(wired, url):
    _, tools, _ = wired
    assert verifier_url_problem(url) is not None
    with pytest.raises(agent.AgentError, match="malformed"):
        agent.attest(url, save=False)
    assert tools.calls == []


@pytest.mark.parametrize("a, b", [("https://a.example/x/", "https://a.example/x"), ("https://a.example/", "https://a.example"),
                                  ("HTTPS://a.example", "https://a.example"), ("http://[::1]:9/", "http://[::1]:9")])
def test_the_identity_of_a_verifier_ignores_its_spelling_also_when_called_directly(a, b):
    """tgos attest strips trailing slashes itself; ak_home must give one place whoever calls it."""
    assert agent.verifier_identity(a) == agent.verifier_identity(b) and agent.ak_home(a) == agent.ak_home(b)



def test_on_tgos_the_state_directory_keeps_its_mode_and_the_keys_are_still_root_only(wired):
    """TGOS's tmpfiles rule makes /var/lib/tgos 0755 for the dashboard; a loose aks/ left there is tightened (RA80-7)."""
    state, _, ak_sent_to = wired
    state.mkdir(mode=0o755)
    os.chmod(state, 0o755)
    (state / "aks").mkdir(mode=0o755)
    os.chmod(state / "aks", 0o755)
    ak_sent_to("https://a.example")
    home = agent.ak_home("https://a.example")
    assert stat.S_IMODE(state.stat().st_mode) == 0o755
    assert stat.S_IMODE((state / "aks").stat().st_mode) == 0o700 and stat.S_IMODE(home.stat().st_mode) == 0o700
    assert stat.S_IMODE((home / "ak.priv").stat().st_mode) == 0o600


def test_two_runs_at_once_for_a_new_verifier_make_one_ak(monkeypatch, tmp_path):
    """The dashboard's run and a command's can meet; without the lock both made an AK and one result named a key that
    the disk no longer held (RA80-3)."""
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")
    tools = Tools()

    def slow(args, cwd, input_=None):
        if args[0] == "tpm2_createak":
            time.sleep(0.3)
        return tools(args, cwd, input_)
    monkeypatch.setattr(agent, "_run", slow)
    home = agent.ak_home("https://a.example")
    got: list[bytes] = []

    def run(i):
        w = tmp_path / f"w{i}"
        w.mkdir()
        got.append(agent.prepare_keys(w, home)[2])
    threads = [threading.Thread(target=run, args=(i,)) for i in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert tools.calls.count("tpm2_createak") == 1 and len(set(got)) == 1 and len(got) == 3
    assert (home / "ak.pub").read_bytes() == got[0]


@pytest.mark.parametrize("url", ["https://a.example/?tenant=1", "https://a.example?x", "https://a.example/#f",
                                 "https://a.example/?", "https://a.example#"])
def test_a_verifier_url_with_a_query_or_a_fragment_is_refused_before_the_tpm_is_used(wired, url):
    """The agent appends /v1/sessions to the URL, so a query would end in the middle of a path (RA80-4)."""
    _, tools, _ = wired
    assert "query or a fragment" in (verifier_url_problem(url) or "")
    with pytest.raises(agent.AgentError, match="query or a fragment"):
        agent.attest(url, save=False)
    assert tools.calls == []


@pytest.mark.parametrize("a, b", [
    ("https://a.example.", "https://a.example"),
    ("http://[0:0:0:0:0:0:0:1]:9", "http://[::1]:9"),
    ("http://[::FFFF:7f00:1]:9", "http://[::ffff:127.0.0.1]:9"),
    ("https://b\u00fccher.example", "https://xn--bcher-kva.example"),
    ("https://a.example/%7e/x", "https://a.example/~/x"),
    ("https://a.example/%7E/x", "https://a.example/~/x"),
    ("https://a.example/a%2fb", "https://a.example/a%2Fb"),
    ("https://a.example/x/./y", "https://a.example/x/y"),
    ("https://a.example/x/../y", "https://a.example/y"),
    ("https://a.example/..", "https://a.example"),
])
def test_more_spellings_of_one_verifier_are_one_verifier(a, b):
    """A saved `--expect-ak-name` keeps working whichever spelling the user types (RA80-5)."""
    assert agent.verifier_identity(a) == agent.verifier_identity(b)


@pytest.mark.parametrize("a, b", [("https://a.example/a%2Fb", "https://a.example/a/b"),
                                  ("https://a.example/X", "https://a.example/x"),
                                  ("http://[::1]:9", "http://127.0.0.1:9")])
def test_paths_and_addresses_that_differ_stay_apart(a, b):
    assert agent.verifier_identity(a) != agent.verifier_identity(b)


def test_a_host_that_cannot_be_written_in_idna_still_gives_a_place_and_no_exception():
    assert agent.ak_home("https://\udcff.example").parent.name == "aks"
