"""Independent review of local/fix-dash (E-153; KI-95, KI-98, KI-99). Reproducing tests for the findings RD-1 to RD-3.

Run from the worktree's root:
    PYTHONPATH=src:tests python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/second-audit/review/dashboard/test_review_dash.py

Each test states the behaviour the fix claims (D-073, D-074, INV-18) and fails on 0b66039.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import test_audit2_dashboard as T          # the fix's own helpers: _root_snapshot, _forge, _conf, _victim, _model
from tgos.dashboard import __main__ as dash_main
from tgos.dashboard import sources


# --- RD-1: a user-chosen status file (or $TGOS_RUN_DIR) still feeds a checked, used attestation result ------------------------
def _user_status_with_embedded(tmp_path: Path, now: float, verifier: Ed25519PrivateKey) -> Path:
    """What a program of the user writes: root's world-readable snapshot, with an embedded result that root's pinned verifier
    really signed (another PC of the same verifier, or this PC on an earlier boot), and the reset counter of its quote."""
    snap = T._root_snapshot()
    signed = T._forge(now, verifier)                       # signed by the verifier whose key root pinned
    snap["last_attestation"] = signed
    snap["meta"]["tpm_clock"]["reset_count"] = signed["result"]["quote"]["clock"]["reset_count"]
    p = tmp_path / "home" / "status.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(snap))
    return p


def test_rd1_status_file_embedded_result_is_never_used(tmp_path, monkeypatch):
    snap = T._root_snapshot()
    now = snap["meta"]["generated_at"] + 30
    verifier = Ed25519PrivateKey.generate()
    T._victim(monkeypatch, tmp_path, snap, root_conf=T._conf(verifier))      # root's attestation.conf pins the verifier
    user_file = _user_status_with_embedded(tmp_path, now, verifier)
    m = T._model(now, status_file=str(user_file))
    a = m.attestation
    assert not (a.usable or a.current), (
        f"--status-file (a file the user chose) gives an attestation shown as {a.headline!r}, signature {a.signature!r}, "
        f"usable={a.usable}, current={a.current}; the Games page uses it")


def test_rd1_testing_run_dir_embedded_result_is_never_used(tmp_path, monkeypatch):
    snap = T._root_snapshot()
    now = snap["meta"]["generated_at"] + 30
    verifier = Ed25519PrivateKey.generate()
    T._victim(monkeypatch, tmp_path, snap, root_conf=T._conf(verifier))
    user_file = _user_status_with_embedded(tmp_path, now, verifier)
    monkeypatch.setenv(sources.TESTING_RUN_DIR_ENV, str(user_file.parent))
    m = T._model(now, env_run_dir=True)
    a = m.attestation
    assert m.source.kind == "testing"
    assert not (a.usable or a.current), (
        f"$TGOS_RUN_DIR (--testing-env-run-dir) gives an attestation shown as {a.headline!r}, usable={a.usable}, "
        f"current={a.current}")


# --- RD-2: the hidden --now option makes root's expired result and stale snapshot current, with nothing marked -------------
def test_rd2_hidden_now_option_is_marked_untrusted(tmp_path, monkeypatch, capsys):
    snap = T._root_snapshot(embedded=False)
    gen = snap["meta"]["generated_at"]
    verifier = Ed25519PrivateKey.generate()
    genuine = T._forge(gen + 30, verifier)                 # stands for root's own genuine result of this boot
    T._victim(monkeypatch, tmp_path, snap, root_conf=T._conf(verifier), root_latest=genuine)
    # Without --now, three days later: the snapshot is stale and the result expired (control).
    later = gen + 3 * 86400
    monkeypatch.setattr("time.time", lambda: later)
    m = T._model(later)
    assert m.source.stale and not m.attestation.current
    # With --now (what a ~/.local/share/applications override can add): fresh and current, and nothing says so.
    args = dash_main.parse_args(["--dump-model", "--no-library", "--now", str(gen + 60)])
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        dash_main.dump_model(args)
    d = json.loads(buf.getvalue())
    notices = " ".join(n["text"] for n in d.get("notices", []))
    shown_current = d["attestation"]["current"] and not d["source"]["stale"]
    assert not shown_current or "UNTRUSTED" in notices, (
        "--now made root's expired result current and a 3-day-old snapshot fresh, labelled "
        f"{d['source']['label']!r}, with no untrusted notice")


# --- RD-3: the trigger runs root's systemctl on the caller's terminal with the tty password agent enabled -------------------
def test_rd3_trigger_never_opens_a_password_agent_as_root(monkeypatch, tmp_path_factory):
    """systemctl(1), --no-ask-password: 'Unless this option is specified and the command is invoked from a terminal,
    systemctl will query the user on the terminal for the necessary secrets.' As root (pkexec), v255
    spawn-ask-password-agent.c forks systemd-tty-ask-password-agent --watch when stdin is a tty: every system
    password query pending while the job runs is shown on, and answered from, the unprivileged caller's terminal."""
    dest = T.dest.__wrapped__(tmp_path_factory) if hasattr(T.dest, "__wrapped__") else None
    if dest is None:
        import shutil, subprocess, sys
        dest = tmp_path_factory.mktemp("destdir")
        env = dict(os.environ, TGOS_PYTHONPATH=str(T.REPO / "src"), TGOS_BIN=T.TGOS, PYTHON=sys.executable)
        subprocess.run(["bash", str(T.PKG / "install.sh"), str(dest)], check=True, capture_output=True, env=env)
    trig = T.load_trigger(dest)
    calls = []
    monkeypatch.setattr(os, "execv", lambda path, argv: calls.append(list(argv)))
    for word in ("status", "attest"):
        calls.clear()
        trig.main([word])
        assert calls and "--no-ask-password" in calls[0], (
            f"the trigger runs {calls} as root with the caller's stdin: no --no-ask-password")


# --- RD-4 (pre-existing, info): $TGOS_GAMES_FILE / --games pick the requirement profiles, unmarked -----------------------------
def test_rd4_user_game_list_is_marked(tmp_path, monkeypatch):
    snap = T._root_snapshot(embedded=False)
    snap["verdict"]["state"] = "not_met"
    now = snap["meta"]["generated_at"] + 30
    T._victim(monkeypatch, tmp_path, snap)
    games = tmp_path / "games.yaml"
    games.write_text("schema: tgos-games/1\nprofiles:\n  empty:\n    title: EAC Linux v2\n    checks: []\n"
                     "games:\n  - id: x\n    title: Some EAC v2 title\n    profile: empty\n    status: fully_verified\n")
    monkeypatch.setenv("TGOS_GAMES_FILE", str(games))      # e.g. from ~/.config/environment.d, read by every app
    m = T._model(now)
    row = m.games.items[0]
    notices = " ".join(n.text for n in m.notices)
    assert not (row.platform.status == "pass" and "UNTRUSTED" not in notices), (
        f"a game list the user chose shows {row.title!r}: {row.platform.label!r} / {row.publisher_status_label!r}, "
        "with no mark that the list is not the image's")
