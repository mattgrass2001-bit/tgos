"""Counterfactual (mutation) runs for the round-3 protocol fixes: put ONE pre-fix behaviour back into a copy of the
fixed tree and show that the regression test written for it fails; the unmutated tree passes the same tests.

usage: python3 mutate.py WORKTREE OUTFILE   (runs inside tgos-lab)"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WORK = Path(sys.argv[1])
OUT = Path(sys.argv[2])
T = "tests/test_protocol_hardening.py::"
MUTATIONS = [
    ("verifier-10 session burn: consume the session before the activation-token check",
     "src/tgos/verifier/service.py",
     "        sess = self._open_session(sid)\n        ev = self._admit(sid, sess, body)\n        self._consume(sid, sess)\n",
     "        sess = self._open_session(sid)\n        self._consume(sid, sess)\n        ev = self._admit(sid, sess, body)\n",
     T + "test_a_session_cannot_be_burnt_by_a_party_that_only_knows_its_id"),
    ("verifier-10 concurrency cap: no slot per connection",
     "src/tgos/verifier/service.py",
     "            if not verifier.http_slots.acquire(blocking=False):\n                return self._busy()\n"
     "            try:\n                super().handle()\n            finally:\n                verifier.http_slots.release()\n",
     "            super().handle()\n",
     T + "test_concurrency_cap_answers_503_and_bounds_threads"),
    ("verifier-10 request deadline: plain per-operation socket timeout only",
     "src/tgos/verifier/service.py",
     "            self.rfile = io.BufferedReader(_DeadlineReader(self.connection, time.monotonic() + self.request_deadline,\n"
     "                                                           self.timeout), 65536)\n"
     "            plain.close()   # drops the makefile() reference only; the socket stays open\n",
     "            pass\n",
     T + "test_request_deadline_disconnects_a_trickling_client"),
    ("verifier-10 hard thread cap in the bounded server removed",
     "src/tgos/verifier/service.py",
     "        if not self._thread_slots.acquire(blocking=False):\n            try:",
     "        if False:\n            try:",
     T + "test_bounded_server_refuses_beyond_its_thread_cap"),
    ("verifier-5 MB-3 only when /proc/cmdline and a measured cmdline exist (round-2 condition)",
     "src/tgos/verifier/service.py",
     "        checks.append(runtime_cmdline_check(mb, rt, ctx.log_bound))\n",
     "        if mb and mb.kernel_cmdline is not None and rt.proc_cmdline:\n"
     "            checks.append(runtime_cmdline_check(mb, rt, ctx.log_bound))\n",
     T + "test_mb3_is_never_silently_absent"),
    ("verifier-5 platform fields not labelled attester-reported",
     "src/tgos/verifier/service.py",
     '"virtualization": ATTESTER_REPORTED, "kernel": ATTESTER_REPORTED,',
     '"virtualization": "tpm", "kernel": "tpm",',
     T + "test_platform_fields_from_the_attester_are_labelled_in_the_signed_result"),
    ("verifier-6 qualifiedSigner not passed to verify_quote in enforce mode",
     "src/tgos/verifier/service.py",
     "expected_qualified_signer=expected_qn if enforce_qn else None)",
     "expected_qualified_signer=None)",
     T + "test_enforcing_verifier_meets_a_sealed_protected_boot_and_rejects_a_foreign_signer"),
    ("verifier-6 verify_quote ignores a qualifiedSigner mismatch",
     "src/tgos/tpm/quote.py",
     "        if not res.qualified_signer_matches:\n",
     "        if False:\n",
     T + "test_verify_quote_enforces_the_expected_qualified_signer_on_the_genuine_quote"),
    ("verifier-6 `tgos verifier` defaults to report",
     "src/tgos/cli.py",
     'choices=("enforce", "report"), default="enforce"',
     'choices=("enforce", "report"), default="report"',
     T + "test_tgos_verifier_cli_enforces_the_qualified_signer_by_default"),
    ("verifier-4/agent-7 unpinned `tgos attest` exits with the verdict code",
     "src/tgos/cli.py",
     "    if not authenticated:\n        return EXIT_UNAUTHENTICATED\n",
     "",
     T + "test_unpinned_attest_is_never_authoritative"),
    ("agent-10 latest.json without boot_id",
     "src/tgos/agent/agent.py",
     'result["boot_id"] = current_boot_id()',
     'result["boot_id"] = None',
     T + "test_unpinned_attest_is_never_authoritative"),
    ("agent-10 status cannot tell an earlier boot",
     "src/tgos/cli.py",
     "        same = rec == boot_id\n",
     "        same = True\n",
     T + "test_status_shows_authentication_and_the_boot_of_the_saved_result"),
    ("verifier-4 plain http:// to a non-loopback verifier accepted",
     "src/tgos/agent/agent.py",
     "    if problem:\n        raise AgentError(problem)\n",
     "    if False:\n        raise AgentError(problem)\n",
     T + "test_plain_http_to_a_non_loopback_verifier_is_refused_unless_allowed"),
    ("verifier-4 a self-signed malformed answer is saved and printed",
     "src/tgos/agent/agent.py",
     '    check_result_shape(result["result"])\n',
     "",
     T + "test_a_malformed_self_signed_answer_is_refused_not_printed"),
    ("verifier-4 malformed pinned key accepted",
     "src/tgos/agent/agent.py",
     "    if len(raw) != 32:\n",
     "    if False:\n",
     T + "test_a_malformed_pinned_key_is_refused_before_any_tpm_work"),
    ("verifier-4 redirects followed (urllib default opener)",
     "src/tgos/agent/agent.py",
     "with _OPENER.open(req, timeout=timeout) as resp:",
     "with urllib.request.urlopen(req, timeout=timeout) as resp:",
     T + "test_verifier_redirects_are_not_followed"),
    ("verifier-4 dashboard uses an unpinned result",
     "src/tgos/dashboard/model.py",
     '    if pinned is None:\n        view.status = "warn"\n',
     '    if False:\n        view.status = "warn"\n',
     T + "test_dashboard_never_uses_an_unpinned_result"),
    ("verifier-4 dashboard offers attestation without a pinned key",
     "src/tgos/dashboard/model.py",
     "    elif not cfg.verifier_public_key:\n",
     "    elif False:\n",
     T + "test_dashboard_offers_attestation_only_with_a_pinned_key_and_an_allowed_transport"),
    ("verifier-4 dashboard helper counts an unpinned run as success",
     "src/tgos/dashboard/helper.py",
     '                if record["authenticated"]:\n',
     "                if True:\n",
     "tests/test_dashboard_helper.py::test_attest_success_records_state"),
    ("verifier-4 dashboard pkexec path accepts an unauthenticated result",
     "src/tgos/dashboard/actions.py",
     '        if data.get("agent_check") != "authenticated" or res.returncode == 5:\n',
     "        if False:\n",
     "tests/test_dashboard_helper.py::test_interpret_attest"),
    ("verifier-9 verify-result ignores --challenge",
     "src/tgos/cli.py",
     '    if want_challenge is not None and r.get("relying_party_challenge") != want_challenge:\n',
     "    if False:\n",
     T + "test_verify_result_checks_challenge_ak_name_and_ek_pseudonym"),
    ("verifier-10 evidence format: missing quote raises KeyError, not a field-named refusal",
     "src/tgos/evidence.py",
     '        q = _field(d, "quote", dict)\n',
     '        q = d["quote"]\n',
     T + "test_evidence_format_errors_name_the_field"),
]


def run(src_root: Path, node: str) -> tuple[int, str]:
    env = dict(os.environ, PYTHONPATH=str(src_root / "src"), PYTHONDONTWRITEBYTECODE="1")
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "--tb=line", "-rf", node],
                       cwd=WORK, env=env, capture_output=True, text=True, timeout=600)
    lines = [ln for ln in p.stdout.splitlines() if ln.strip()]
    why = [ln for ln in lines if ".py:" in ln and ("Error" in ln or "assert" in ln or "Failed" in ln)][:1]
    tail = why + lines[-1:]
    return p.returncode, " | ".join(x.strip()[-220:] for x in tail)


lines = [f"# mutation runs on {WORK} (each: one fix reverted in a copy of src/, then its test)"]
ok = True
nodes = sorted({m[4] for m in MUTATIONS})
for node in nodes:
    rc, tail = run(WORK, node)
    lines.append(f"UNMUTATED {'PASS' if rc == 0 else 'FAIL'} rc={rc} {node} :: {tail}")
    ok &= rc == 0
for title, rel, old, new, node in MUTATIONS:
    tmp = Path(tempfile.mkdtemp(prefix="tgos-mut-"))
    shutil.copytree(WORK / "src", tmp / "src", ignore=shutil.ignore_patterns("__pycache__"))
    for extra in ("data", "tools", "image"):          # src/tgos resolves data/ (well-known keys) next to src/
        (tmp / extra).symlink_to(WORK / extra)
    f = tmp / rel
    text = f.read_text()
    n = text.count(old)
    if n != 1:
        lines.append(f"MUTATION NOT APPLIED ({n} matches) {title}")
        ok = False
        continue
    f.write_text(text.replace(old, new))
    rc, tail = run(tmp, node)
    summary_line = tail.rsplit(" | ", 1)[-1]
    real_failure = rc != 0 and " failed" in summary_line and " error" not in summary_line
    verdict = ("test FAILS (fix is load-bearing)" if real_failure else
               "test PASSES (mutation not caught!)" if rc == 0 else "ERROR (not a test failure - harness problem)")
    ok &= real_failure
    lines.append(f"MUTANT {verdict}: {title}\n    {node}\n    {tail}")
    shutil.rmtree(tmp, ignore_errors=True)
lines.append(f"# overall: {'every mutant caught, unmutated tree green' if ok else 'PROBLEM - see above'}")
OUT.write_text("\n".join(lines) + "\n")
print("\n".join(lines))
