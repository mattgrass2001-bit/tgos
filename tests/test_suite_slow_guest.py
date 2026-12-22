"""The VM suite when the VM answers slowly (N-12 in 0.1.9's release run, E-286): the call that asks for the agent's options is made again
and never turns into the case's result, and the first phase waits until the walk that gives the files fs-verity has ended."""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent / "system"))

from securitysuite import cases  # noqa: E402
from securitysuite.lab import LabError  # noqa: E402

HELP = "usage: tgos attest [-h] --verifier URL [--verifier-key KEY] [--allow-insecure-http] [--json]\n"
DROPPED = (255, "", "Timeout, server 127.0.0.1 not responding.")


def ctx_with(answers):
    """A Ctx without a lab: `answers` are what ssh (or sudo) gives, in order; the last one stays."""
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return answers[min(len(calls), len(answers)) - 1]
    ctx = cases.Ctx.__new__(cases.Ctx)
    ctx.lab = SimpleNamespace(ssh=run, sudo=run)
    ctx.target = SimpleNamespace(tgos="tgos")
    ctx.guest_verifier, ctx.pubkey = "http://10.0.2.2:8080", "KEY="
    return ctx, calls


@pytest.fixture(autouse=True)
def clock(monkeypatch):
    t = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(cases.time, "time", lambda: t.now)
    monkeypatch.setattr(cases.time, "sleep", lambda s: setattr(t, "now", t.now + s))
    return t


def test_the_flags_are_there_after_a_help_call_without_an_answer():
    ctx, calls = ctx_with([DROPPED, (0, HELP, ""), (0, '{"result": {}}', "")])
    doc, _ = ctx.attest("http://10.0.2.2:8081", key="OTHER=")
    assert doc == {"result": {}}
    assert calls[-1] == "tgos attest --verifier http://10.0.2.2:8081 --allow-insecure-http --verifier-key OTHER= --json"


@pytest.mark.parametrize("answer", [DROPPED, (0, "", ""), (127, "", "tgos: command not found")])
def test_no_help_text_is_an_error_of_the_harness_and_no_attestation_is_made(answer):
    ctx, calls = ctx_with([answer])
    with pytest.raises(LabError, match="gave no text, 3 times"):
        ctx.attest()
    assert calls == ["tgos attest --help"] * 3


def test_an_old_agent_without_the_options_gets_none():
    ctx, calls = ctx_with([(0, "usage: tgos attest --verifier URL [--json]\n", ""), (0, "{}", "")])
    ctx.attest()
    assert calls[-1] == "tgos attest --verifier http://10.0.2.2:8080 --json"


def walk(load="loaded", active="inactive", ended="0", unmarked="2"):
    return 0, f"load={load}\nactive={active}\nended={ended}\nunmarked={unmarked}\nuptime=60\n", ""


def test_the_wait_lasts_until_the_walk_has_marked_the_deployments():
    ctx, calls = ctx_with([walk(), DROPPED, walk(active="active"), walk(active="active", unmarked="1"), walk(ended="250000000", unmarked="0")])
    assert cases.wait_verity_walk(ctx).startswith("every deployment is marked (waited 20 s")
    assert len(calls) == 5


@pytest.mark.parametrize("answer,said", [
    (walk(load="not-found"), "this version has no tgos-verity-migrate.service"),
    (walk(unmarked="0"), "every deployment is marked (waited 0 s)"),
    (walk(active="inactive", ended="250000000", unmarked="2"), "the walk has ended, 2 deployment(s) not marked"),
    (walk(active="failed", ended="250000000", unmarked="2"), "the walk has ended, 2 deployment(s) not marked"),
    (walk(active="active", ended="0"), "NOT ended within 3600 s"),
    (walk(active="active", ended="250000000"), "NOT ended within 3600 s"),     # a second run of the unit is still at work
    (walk(), "NOT ended within 3600 s"),                                       # the timer has not started it yet
    (DROPPED, "NOT ended within 3600 s: {}"),
])
def test_what_the_wait_says(answer, said):
    ctx, _ = ctx_with([answer])
    assert cases.wait_verity_walk(ctx).startswith(said)
