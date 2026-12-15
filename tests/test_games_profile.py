"""The dashboard's Games page must judge Easy Anti-Cheat titles by the same checks as the verdict (D-009).

Found on 2026-12-08 while looking at the dashboard of the real 0.1.2 image: the requirement profile in data/games/games.yaml still listed
only Epic's 12 checks, so with a failing K-6 or PM-2 the overview said NOT MET and the Games page "Platform requirements satisfied".
tests/fixtures/status-tgos-0.1.2-protected.json is `tgos status --json` of the system installed from the 0.1.2 ISO (E-046, VIRTUAL)."""
from __future__ import annotations

import base64
import copy

import pytest

from tgos.dashboard.sources import load_games
from tgos.policy.checks import VERDICT_CHECKS
from tgos.verifier.service import canonical, result_lifetime

from test_dashboard_model import REPO, TEST_KEY, game, make, pinned_test_key, status, with_lifetime


def real_games() -> dict:
    data, _, err = load_games(str(REPO / "data/games/games.yaml"))
    assert not err, err
    return data


def test_the_eac_profile_is_the_verdict():
    assert real_games()["profiles"]["eac-linux-v2"]["checks"] == list(VERDICT_CHECKS)


def current_status() -> dict:
    """The 0.1.2 status as a tgos with K-10 (E-211, D-106) writes it: the same boot, plus K-10's result."""
    st = copy.deepcopy(status("tgos-0.1.2-protected"))
    st["checks"].append({"id": "K-10", "title": "Kernel and initrd of a published TGOS release", "status": "pass",
                         "basis": "measured", "detail": "", "remediation": ""})
    st["verdict"]["counted_checks"] = list(VERDICT_CHECKS)
    return st


def test_an_honest_protected_boot_satisfies_the_profile():
    m = make(current_status(), gm=real_games())
    g = game(m, "fortnite").platform
    assert m.verdict.state == "met_on_virtual_tpm" and g.state == "satisfied" and g.status == "warn" and g.warnings == ["TPM-1"], g


def test_a_status_without_k10_does_not_satisfy_the_profile():
    """A status written before K-10 existed (E-211) proves nothing about the boot files: not evaluated, never satisfied."""
    g = game(make(status("tgos-0.1.2-protected"), gm=real_games()), "fortnite").platform
    assert g.state == "not_evaluated" and g.missing == ["K-10"], g


@pytest.mark.parametrize("failing", ["K-6", "PM-2", "K-10"])
def test_the_games_page_agrees_with_the_verdict(failing):
    st = current_status()
    next(c for c in st["checks"] if c["id"] == failing)["status"] = "fail"
    g = game(make(st, gm=real_games()), "fortnite").platform
    assert g.state == "not_satisfied" and g.failing == [failing], g


def test_a_huge_signed_time_does_not_stop_the_dashboard():
    """Only the pinned verifier key can sign such a result, but a display that does not load helps nobody."""
    st = with_lifetime(status("dash-fc45-protected-attested"))
    assert make(st, source="helper", cfg=pinned_test_key()).attestation.issued_at
    signed = st["last_attestation"]
    signed["result"]["issued_at"] = 10 ** 400
    signed["signature"] = base64.b64encode(TEST_KEY.sign(canonical(signed["result"]))).decode()
    att = make(st, source="helper", cfg=pinned_test_key()).attestation
    assert att.issued_at is None and not att.current


def test_signed_lifetime_is_written_for_people():
    r = {"issued_at": 1796721298, "expires_at": 1796721898}
    assert result_lifetime(r, now=1796721309) == ("valid", "valid until 2026-12-08 09:24:58 UTC (589 s left by this machine's clock)")
    assert result_lifetime(r, now=1796721900)[1].startswith("EXPIRED at 2026-12-08 09:24:58 UTC (2 s ago")
    far = {"issued_at": 10 ** 17, "expires_at": 10 ** 17 + 640}          # year 3,170,979,222: outside the calendar, no crash
    assert result_lifetime(far, now=10 ** 17) == ("valid", f"valid until {10 ** 17 + 640} (640 s left by this machine's clock)")
