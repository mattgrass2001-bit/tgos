"""tgos command line: local status, remote attestation, development verifier."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import re
import signal
import sys
from pathlib import Path

from . import __version__
from .policy.baseline import TPM_BOUND_BASES  # one definition, shared with the baselines (D-215)

SYMBOL = {"pass": "PASS", "fail": "FAIL", "warn": "WARN", "unknown": "????", "n/a": " n/a"}


def _for_terminal(doc):
    """`doc` with the control characters of its texts written out (\\x1b, \\n): no escape sequence of a verifier reaches the terminal (review RB-10)."""
    if isinstance(doc, str):
        return "".join(c if c.isprintable() else repr(c)[1:-1] for c in doc)
    if isinstance(doc, dict):
        return {k: _for_terminal(v) for k, v in doc.items()}
    return [_for_terminal(v) for v in doc] if isinstance(doc, list) else doc


def _print_checks(checks: list[dict], verdict: dict, header: str) -> None:
    print(header)
    for c in checks:
        print(f"  [{SYMBOL.get(c['status'], c['status'])}] {c['id']:6} {c['title']}  ({c['basis']})")
        print(f"           {c['detail']}")
        if c["status"] in ("fail", "warn") and c.get("remediation"):
            print(f"           -> {c['remediation']}")
    print(f"\nEAC Linux v2 platform requirements: {verdict['state'].upper()}"
          + (f"  failing: {', '.join(verdict['failing'])}" if verdict["failing"] else ""))
    if unproven := [*verdict.get("unverified", []), *verdict.get("not_evaluated", [])]:
        print(f"Not proven, and that counts as not met: {', '.join(_check_id(i) for i in unproven)}")
    print(f"  {verdict['note']}")


# Exit codes (documented in docs/protected-gaming-mode.md): 0 met, 1 not met, 2 error, 3 met only on a virtual TPM or in a virtual machine,
# 4 insufficient privilege, 5 result NOT authenticated (no pinned verifier key: never authoritative, whatever verdict
# it carries). Verdict exit codes always come with complete output. `tgos verify-result`: 0 valid for the pinned key
# (and every --challenge/--expect-* matches), 1 invalid/expired/mismatch, 2 unreadable input, 5 no key pinned.
# Any command: 130 stopped with Ctrl+C, 141 whoever read the output ended first (main). No failure ends with the code of a verdict.
EXIT = {"met": 0, "not_met": 1, "met_on_virtual_tpm": 3}
EXIT_ERROR, EXIT_PRIVILEGE, EXIT_UNAUTHENTICATED = 2, 4, 5
UNAUTHENTICATED_BANNER = ("UNAUTHENTICATED RESULT: no verifier public key is pinned (--verifier-key, or VERIFIER_PUBLIC_KEY "
                          "in /etc/tgos/attestation.conf). Anyone able to answer for the verifier could have produced it; "
                          "it is NOT authoritative, whatever verdict it shows (exit code 5).")


def _latest_path() -> Path:
    from .agent.agent import latest_path
    return Path(str(latest_path()))


def _pinned_verifier_key() -> str | None:
    """VERIFIER_PUBLIC_KEY from /etc/tgos/attestation.conf, read as the attestation reads it (audit L-5)."""
    from .agent.agent import _config
    return _config().verifier_public_key


def _load_last_attestation() -> tuple[dict | None, str]:
    from .agent.agent import MAX_SAVED
    from .evidence import strict_json_loads

    latest = _latest_path()
    if not latest.exists():
        return None, ""
    try:
        with latest.open("rb") as f:                         # read with a bound (audit L-2): the agent saves no more
            raw = f.read(MAX_SAVED + 1)
        if len(raw) > MAX_SAVED:
            return None, f"last attestation unreadable (larger than {MAX_SAVED} bytes)"
        data = strict_json_loads(raw)                       # a key twice or deep nesting: unreadable (audit VER-3, VER-4)
        data["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]  # noqa: B018 - shape check
        return data, ""
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return None, f"last attestation unreadable ({exc.__class__.__name__})"


def describe_last_attestation(att: dict, pinned_key: str | None, boot_id: str | None, now: float | None = None,
                              tpm_answers: bool = True) -> dict:
    """How far the saved result can be relied on HERE: its signature re-checked with the pinned key (the agent's own
    annotations are unsigned and never trusted), whether the agent recorded it during this boot (agent-10), and its
    signed lifetime (review PROTO-2: a result without a valid expires_at is never current). `current` is true only for
    an authenticated result of this boot (or of an unknown boot) within its lifetime, while the TPM that signed it still
    answers: `tpm_answers` false means that this status check could read nothing from it (KI-204)."""
    from .verifier.service import clock_note, result_lifetime, verify_result_signature

    if not pinned_key:
        auth, text = None, "UNAUTHENTICATED (no VERIFIER_PUBLIC_KEY pinned): not authoritative"
    elif verify_result_signature(att, pinned_key):
        auth, text = True, "authenticated with the pinned verifier key"
    else:
        auth, text = False, "SIGNATURE DOES NOT VERIFY with the pinned VERIFIER_PUBLIC_KEY: ignore this result"
    rec = att.get("boot_id") if isinstance(att.get("boot_id"), str) else None
    if rec and boot_id:
        same = rec == boot_id
        boot_text = "recorded during this boot" if same else f"FROM AN EARLIER BOOT (boot_id {rec}, this boot {boot_id})"
    else:
        same, boot_text = None, "boot unknown: no boot_id recorded, may be from an earlier boot"
    lifetime, lifetime_text = result_lifetime(att.get("result"), now)
    if lifetime != "valid":
        note = clock_note(att)
        lifetime_text = "NOT CURRENT: " + lifetime_text + (f"; {note}" if note else "")
    if not tpm_answers:
        lifetime_text += "; NOT CURRENT: the TPM that this result is about does not answer now"
    return {"authenticated": auth, "signature": text, "same_boot": same, "boot": boot_text,
            "boot_id": rec, "current_boot_id": boot_id, "lifetime": lifetime, "lifetime_text": lifetime_text,
            "tpm_answers": tpm_answers,
            "current": bool(auth and same is not False and lifetime == "valid" and tpm_answers)}


def cmd_status(args) -> int:
    from .policy.checks import eac_v2_verdict, evaluate, without_uefi
    from .policy.wellknown import WellKnownKeys
    from .status import accounts, boardinfo, collectors, guards, sbcerts, tpminfo, tpmrefcode

    if hasattr(os, "geteuid") and os.geteuid() != 0:
        # Without root the event log and EFI variables are unreadable; reporting that as platform failures would be
        # made-up evidence (review agent-6).
        print("`tgos status` needs an administrator's rights. Run `ujust tgos-status` instead, or open TGOS Security.", file=sys.stderr)
        return EXIT_PRIVILEGE
    rt = collectors.collect_runtime()
    local = collectors.collect_local_measured_boot()
    checks = evaluate(local.measured, rt, WellKnownKeys.load(), local.context)
    if not collectors.started_by_uefi():
        without_uefi(checks)
    verdict = eac_v2_verdict(checks)
    tpm = tpminfo.read_linux(rt.virtualization)   # shown only: never part of a check, the verdict or the exit code (D-047)
    board = boardinfo.read_linux(rt.virtualization)   # the same (D-048)
    tpm = tpminfo.with_reference_code(tpm, board.bios_date, tpmrefcode.me_version(), tpminfo.read_cpu())       # the same (D-367)
    certs = sbcerts.read_linux(rt.virtualization)     # the same (D-080)
    ours = guards.read_linux()     # the same (D-473)
    attestation, att_problem = _load_last_attestation()
    att_check = None
    if attestation:
        from .agent.agent import current_boot_id
        att_check = describe_last_attestation(attestation, _pinned_verifier_key(), current_boot_id(),
                                              tpm_answers=collectors.tpm_answers(local))
    if args.json:
        print(json.dumps({"checks": [c.to_dict() for c in checks], "verdict": verdict,
                          "last_attestation": attestation, "last_attestation_check": att_check,
                          "last_attestation_problem": att_problem or None, "tpm": tpm.to_dict(),
                          "board": board.to_dict(), "secure_boot_certs": certs.to_dict(), "guards": ours.to_dict()}, indent=2))
    else:
        _print_checks([c.to_dict() for c in checks], verdict,
                      f"TGOS platform status (local measurements; kernel {rt.kernel_release}, virt={rt.virtualization})")
        print("\n" + "\n".join(tpminfo.text_lines(tpm)))
        print("\n" + "\n".join(boardinfo.text_lines(board)))
        print("\n" + "\n".join(sbcerts.text_lines(certs)))
        if who := accounts.without_password():        # the same (KI-07), and not in the JSON: people put that into a report
            print("\nAccounts: {}. {} {}".format(accounts.ADVICE[who][0], accounts.MEANS, accounts.ADVICE[who][1]))
        if lines := guards.text_lines(ours):
            print("\n" + "\n".join(lines))
        if attestation:
            r = _for_terminal(attestation["result"])
            by = r["verifier"] if isinstance(r.get("verifier"), dict) else {}
            print(f"\nLast remote attestation (saved; {att_check['boot']}): "
                  f"{r['verdicts']['eac_linux_v2_platform_requirements']['state']} "
                  f"- {att_check['signature']} - {att_check['lifetime_text']} "
                  f"(TPM trust: {r['verdicts'].get('hardware_trust')}, verifier {by.get('name')} "
                  f"{by.get('mode')}, issued_at {r.get('issued_at')})")
        elif att_problem:
            print(f"\n{att_problem}")
        if short := _in_short(checks, verdict):
            print(f"\n{short}")
    return EXIT.get(verdict["state"], 1)


def _in_short(checks, verdict: dict) -> str:
    """The answer at the end of `tgos status`, where a person looks: what the notice at the login says about the same result."""
    from .dashboard.notice import notice_for
    from .dashboard.simple import MEANS
    from .mode import not_recorded

    said = notice_for({"checks": [c.to_dict() for c in checks], "verdict": verdict, "meta": {"last_protected_start_not_recorded": not_recorded()}})
    if said:                                            # there is nothing to click in a terminal
        return said.title + "\n" + re.sub(r"\bClick\b[^.]*\.", "TGOS Security says what to do.", said.body)
    return f"This PC meets the security requirements\n{MEANS}" if verdict["state"] == "met" else ""         # nothing for met_on_virtual_tpm: the note above says what it means


def _check_id(value) -> str:
    """A check id from a result for a terminal: at most 12 characters, anything but A-Z, 0-9 and '-' as '?' (review
    RB-10: no escape sequence of a verifier reaches the terminal)."""
    return re.sub(r"[^A-Z0-9-]", "?", str(value)[:12])


def _baseline_lines(result: dict) -> list[str]:
    """The TGOS baselines a result carries (E-470), one line each, for people; the exit code stays the EAC v2 verdict's."""
    verdicts = result.get("verdicts") if isinstance(result.get("verdicts"), dict) else {}
    lines = []
    for key in sorted(k for k in verdicts if isinstance(k, str) and k.startswith("tgos_baseline_v")):
        v = verdicts[key] if isinstance(verdicts[key], dict) else {}
        missing = v.get("missing") if isinstance(v.get("missing"), list) else []
        lines.append(f"TGOS baseline {_short(v.get('version'))}: {_short(v.get('state'))}"
                     + (f" (missing: {', '.join(_check_id(m) for m in missing[:20])})" if missing else ""))
    return (["", *lines] if lines else [])


def cmd_attest(args) -> int:
    from .agent.agent import AgentError, _config, attest

    for problem in _config().problems:    # never silent: a setting that could not be read is switched off (review RL-2)
        print(f"attestation.conf: {problem}", file=sys.stderr)

    try:
        challenge = bytes.fromhex(args.challenge) if args.challenge else None
        signed = attest(args.verifier, pinned_key=args.verifier_key, challenge=challenge,
                        allow_insecure_http=True if args.allow_insecure_http else None)
    except (AgentError, ValueError, OSError) as exc:
        print(f"attestation failed: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except Exception as exc:  # noqa: BLE001 - a traceback would exit 1, which means 'not met' (audit VER-4)
        print(f"attestation failed: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    r = _for_terminal(signed["result"])
    authenticated = signed.get("agent_check") == "authenticated"
    if args.json:
        from .agent.agent import for_relying_party
        print(json.dumps(for_relying_party(signed), indent=2))     # no boot_id or received_at (D-184)
        if not authenticated:
            print(UNAUTHENTICATED_BANNER, file=sys.stderr)
    else:
        if not authenticated:
            print(UNAUTHENTICATED_BANNER + "\n")
        _print_checks(r["checks"], r["verdicts"]["eac_linux_v2_platform_requirements"],
                      f"Remote attestation by {r['verifier']['name']} ({r['verifier']['mode']}) — TPM trust: {r['platform']['tpm_trust']}"
                      + ("" if authenticated else "  [UNAUTHENTICATED]"))
        for line in _baseline_lines(r):
            print(line)
        if not authenticated:
            print("\n" + UNAUTHENTICATED_BANNER)
        print(f"\n{r['disclaimer']}")
    if not authenticated:
        return EXIT_UNAUTHENTICATED
    return EXIT.get(r["verdicts"]["eac_linux_v2_platform_requirements"]["state"], 1)


def cmd_session(args) -> int:
    """The PC's part of docs/one-pc-one-player.md: questions of a game server in, signed answers out."""
    from .agent.agent import AgentError, Attester, _config, check_pinned_key, many_proofs
    from .session import VERIFIER_PATIENCE, answer_questions

    for stop in (signal.SIGTERM, signal.SIGHUP):    # whoever stops the anti-cheat stops this too: the work folder goes with it
        signal.signal(stop, lambda *_: sys.exit(EXIT_ERROR))
    conf = _config()
    for problem in conf.problems:
        print(f"attestation.conf: {problem}", file=sys.stderr)
    try:
        check_pinned_key(args.verifier_key or conf.verifier_public_key)
        with many_proofs():
            answer_questions(sys.stdin.buffer, sys.stdout, lambda: Attester(
                args.verifier, args.verifier_key, True if args.allow_insecure_http else None, VERIFIER_PATIENCE))
    except (AgentError, OSError) as exc:            # a wrong key, or nobody reads the answers anymore
        print(f"tgos session: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except Exception as exc:  # noqa: BLE001 - a traceback would exit 1, which means 'not met' elsewhere (audit VER-4)
        print(f"tgos session: unexpected {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    return 0


def _at_least_one(text: str) -> int:
    """An argparse type: a whole number of at least 1 (a bad value is a usage error, exit 2, not a traceback)."""
    try:
        n = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a whole number: {text!r}") from None
    if n < 1:
        raise argparse.ArgumentTypeError(f"must be at least 1, not {n}")
    return n


def _answer_limit(text: str) -> int:
    """An argparse type: --answer-limit, 1 to 60 whole seconds."""
    n = _at_least_one(text)
    if n > 60:
        raise argparse.ArgumentTypeError(f"must be at most 60, not {n}")
    return n


def cmd_verifier(args) -> int:
    from .policy.bootfiles import LISTS, boot_files_for, own_list
    from .policy.measured import grub_allowlist_for
    from .policy.wellknown import WellKnownKeys
    from .tpm.ekcert import TrustStore
    from .verifier.service import Verifier, serve

    store = TrustStore()
    for p in args.trust_virtual or []:
        store.add_file(Path(p), "virtual")
    for p in args.trust_virtual_intermediate or []:
        store.add_file(Path(p), "virtual", as_intermediate=True)
    for d in args.trust_physical_dir or []:
        for item in store.add_dir(Path(d), "physical"):
            print(f"[verifier] in {d}: {item[:300]}", flush=True)
    for d in args.physical_intermediates_dir or []:
        skipped = store.add_dir(Path(d), "physical", as_intermediate=True)
        if skipped:
            print(f"[verifier] {len(skipped)} intermediates in {d} not usable (non-strict encoding and not pinned, or "
                  "not verifiable); chains through them fail closed", flush=True)
            for item in skipped:
                print(f"[verifier]   {item[:200]}", flush=True)
    for item in store.remarks:
        print(f"[verifier] {item}", flush=True)
    # FF3-2: hash-pinned non-strict intermediates are used only after their signature over the original TBS bytes
    # verified with a configured anchor (verify_lenient runs again here in case anchors were added after them).
    store.verify_lenient()
    for li in store.lenient_intermediates:
        print(f"[verifier] pinned non-strict intermediate {li.label} ({li.subject}): "
              + (f"usable, signature verified over its original TBS bytes with {li.verified_by.label}" if li.verified_by
                 else f"NOT used ({li.problem}); chains through it fail closed"), flush=True)
    rv = store.revocations   # D-119: the trust set's revocation list, found next to its index
    if rv is None:
        print("[verifier] no revocation list found next to the trust set: revoked TPM CAs are not refused", flush=True)
    else:
        print(f"[verifier] revocation list {', '.join(rv.sources)}: {rv.count()} revoked certificates from {rv.crls} "
              "CRLs" + "".join(f"; {p}" for p in rv.problems), flush=True)
        for item in store.dropped_anchors:
            print(f"[verifier]   trust anchor NOT used: {item[:300]}", flush=True)
    wk = WellKnownKeys.load(Path(args.wellknown)) if args.wellknown else WellKnownKeys.load()
    absent = [name for name in ("shim-allowlist.json", *LISTS) if own_list(wk.reference, name) is None] if args.wellknown and wk.reference is not None else []
    if absent:                                   # D-466: the package's lists stand in for the operator's, but never without a word
        print(f"[verifier] not in {wk.reference}, so this installed version's own count: {', '.join(absent)}", flush=True)
    grubs = grub_allowlist_for(wk)
    for what, lst in (("first boot loaders (shim)", wk.shims), ("GRUB builds", grubs)):          # one that cannot be read ends the start here
        print(f"[verifier] list of {what}: {len(lst)}, read from {lst.source}" + ("" if len(lst) else ", so NO PC passes")
              + (" (read once: a change counts after a restart of the verifier)" if lst is wk.shims else ""), flush=True)
    if not len(wk.shims):                        # it would never pass a PC, not even once the list is there: a service manager starts it again
        print("[verifier] stopped: put the list there and start the verifier again", file=sys.stderr, flush=True)
        return EXIT_ERROR
    for item in grubs.skipped:
        print(f"[verifier]   cannot be read: {item[:300]}", flush=True)
    files = boot_files_for(wk)
    print(f"[verifier] list of published start files {files.label}, newest release {files.newest_release or 'unknown'}, read from {files.source}", flush=True)
    for item in files.skipped:                   # D-466: never dropped without a word
        print(f"[verifier]   cannot be read: {item[:300]}", flush=True)
    if not files.entries:
        print("[verifier] that list names no start files, so NO PC passes until there is a whole one", flush=True)
    elif files.unusable:
        print("[verifier] a part of that list that cannot be read may withdraw a version, so NO PC passes until the list is repaired", flush=True)
    elif files.refused:
        print("[verifier] kernels of that list that an entry that cannot be read may withdraw are refused until it is repaired", flush=True)
    v = Verifier(store, wk, Path(args.state), require_physical=args.require_physical,
                 qualified_signer=args.qualified_signer_check, key_proof=args.key_proof_check, answer_limit=args.answer_limit,
                 max_connections=args.max_connections,
                 max_appraisals=args.max_appraisals, max_open_sessions=args.max_open_sessions,
                 # Per client address (P-SESS). The defaults follow the global limits: a fixed default at or above a
                 # lowered --max-connections or --max-open-sessions would switch the per-address limit off.
                 max_sessions_per_client=(max(1, args.max_open_sessions // 16) if args.max_sessions_per_client is None
                                          else args.max_sessions_per_client),
                 max_connections_per_client=(max(1, args.max_connections // 2) if args.max_connections_per_client is None
                                             else args.max_connections_per_client),
                 store_limit=None if args.store_limit is None else args.store_limit * 1024 * 1024)
    serve(v, args.host, args.port)
    return 0


def _signed_verdict(result: dict) -> str:
    """The verdict and hardware trust that the signature covers, for people who read verify-result's output instead of
    parsing the file themselves (audit VER-3)."""
    verdicts = result.get("verdicts") if isinstance(result.get("verdicts"), dict) else {}
    eac = verdicts.get("eac_linux_v2_platform_requirements")
    state = eac.get("state") if isinstance(eac, dict) else None
    trust = verdicts.get("hardware_trust")
    return (f"signed verdict: {state if isinstance(state, str) else 'MISSING'}, "
            f"hardware_trust: {trust if isinstance(trust, str) else 'MISSING'}")


# E-261, D-128: the bases on which a check's pass is bound by the TPM: the replayed, quote-bound log ("measured"), the EK
# chain, credential and quote ("tpm"), and a measured request whose attester report can only add a failure (D-023).
# "attester-reported" alone (PM-2) is the attester's word, and "runtime" is a local reading; neither proves a pass.
# TPM_BOUND_BASES itself is in policy/baseline.py.
CHECK_ID = re.compile(r"[A-Z]{1,6}-[0-9]{1,3}")
RELEASE = re.compile(r"(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})\.(0|[1-9][0-9]{0,3})")   # ASCII digits, no leading zeros


def _release(text) -> tuple[int, int, int] | None:
    """A TGOS release name ("0.1.9") as numbers to compare, or None for anything else ("dev", "0.1", " 0.1.9")."""
    m = RELEASE.fullmatch(text) if isinstance(text, str) else None
    return tuple(int(x) for x in m.groups()) if m else None


def _short(value) -> str:
    """A value from the file for a message: its repr, at most 40 characters (review RR-3: a cut repr read as a whole)."""
    text = repr(value)
    return text if len(text) <= 40 else text[:37] + "..."


def _release_floor_problem(checks: list, floor: str) -> str:
    """E-266 (D-131): --require-min-release VERSION needs K-10 once, passed on its measured basis, and the kernel and initrd it
    matched published in VERSION or a later release. An entry that several releases shipped counts by its latest one."""
    found = [c for c in checks if isinstance(c, dict) and c.get("id") == "K-10"]
    if len(found) != 1:
        return f"K-10 is in the result {len(found)} times, and --require-min-release needs it once, passed"
    k10 = found[0]
    if k10.get("status") != "pass":
        return f"--require-min-release needs K-10 passed, and it is {_short(k10.get('status'))}"
    if k10.get("basis") not in TPM_BOUND_BASES:
        return f"K-10 passed on the basis {_short(k10.get('basis'))}, which the TPM does not bind (D-023, D-128)"
    evidence = k10.get("evidence") if isinstance(k10.get("evidence"), dict) else {}
    matched = evidence.get("matched") if isinstance(evidence.get("matched"), dict) else {}
    names = matched.get("releases") if isinstance(matched.get("releases"), list) else []
    want = _release(floor)
    if want is None:                         # the command line refuses it first (exit 2); a direct caller gets a refusal
        return f"--require-min-release {_short(floor)} is not a release name"
    known = sorted({(k, n) for k, n in ((_release(n), n) for n in names) if k is not None})
    if not known:
        return f"K-10's match names no release (releases {_short(names)}), so --require-min-release {floor} cannot hold"
    if known[-1][0] < want:
        shown = ", ".join(n for _, n in known[-3:]) + (f" (and {len(known) - 3} older)" if len(known) > 3 else "")
        return f"K-10 matched the kernel and initrd of {shown}, older than the required {floor}"
    return ""


def _baseline_problem(result: dict, version: int) -> str:
    """E-470 (D-215): --require-baseline VERSION needs the baseline's signed state 'met', and the signed checks must meet it
    when this program judges them itself, so a verifier that signs 'met' over checks that do not meet it is refused."""
    from .policy import baseline

    b = baseline.BASELINES[version]
    verdicts = result.get("verdicts") if isinstance(result.get("verdicts"), dict) else {}
    signed = verdicts.get(b.key)
    if not isinstance(signed, dict):
        return (f"the result carries no TGOS baseline {version} (verdicts.{b.key}): its verifier is older than 0.1.9 or "
                "does not know that version")
    signed_version = signed.get("version")
    if type(signed_version) is not int or signed_version != version:       # review RB-7: not true, not 1.0
        return f"the result's TGOS baseline {version} names the version {_short(signed_version)}"
    if signed.get("state") != "met":
        missing = signed.get("missing") if isinstance(signed.get("missing"), list) else []
        return (f"TGOS baseline {version} is {_short(signed.get('state'))}, and --require-baseline needs 'met' on a "
                f"physical TPM" + (f" (missing: {_short(', '.join(map(str, missing)))})" if missing else ""))
    if verdicts.get("hardware_trust") != "physical":                        # review RB-2
        return (f"TGOS baseline {version} is signed as met, but hardware_trust is {_short(verdicts.get('hardware_trust'))}, "
                "and --require-baseline needs 'physical'")
    own = baseline.judge(result.get("checks"), b)
    if own["state"] != "met":
        return (f"the verifier signed TGOS baseline {version} as met, but its signed checks do not meet it: "
                + "; ".join(own["reasons"][:4]) + (f"; and {len(own['reasons']) - 4} more" if len(own["reasons"]) > 4 else ""))
    return ""


def _baseline_version(text) -> int | None:
    """--require-baseline's number, which this program must know; None when the option is not given."""
    from .policy import baseline

    if text is None:
        return None
    if not (isinstance(text, str) and re.fullmatch(r"[1-9][0-9]{0,3}", text)):
        raise ValueError(f"--require-baseline {text!r:.40} is not a baseline number (as 1)")
    if int(text) not in baseline.BASELINES:
        raise ValueError(f"--require-baseline {text}: this tgos knows TGOS baseline "
                         + ", ".join(map(str, sorted(baseline.BASELINES))) + " (a newer tgos may know more)")
    return int(text)


def _key_proof_gap(result: dict) -> str:
    """Why the signed result does not show that the key behind it is in the TPM (D-365); empty when the TPM certified the key.
    An operator can accept a PC without that proof (--key-proof-check report), and a verifier before 0.9 asks for none:
    whoever relies on the result has to see it."""
    field = result.get("attestation_key")
    proof = field.get("proof") if isinstance(field, dict) else None
    if proof == "certified":
        return ""
    return (("the result has no attestation_key.proof (its verifier is older than 0.9)" if proof is None else
             f"attestation_key.proof is {_short(proof)}") + ", so it does not show that the key behind it is in the TPM")


def _requirement_problems(result: dict, require_met: bool, require_pass: list[str], min_release: str | None = None,
                          require_baseline: int | None = None, require_fixes: int | None = None) -> list[str]:
    """What the signed result lacks for --require-met, each --require-pass CHECK, --require-min-release,
    --require-baseline and --require-fixes (empty when it has all)."""
    problems = []
    verdicts = result.get("verdicts") if isinstance(result.get("verdicts"), dict) else {}
    if require_met:
        eac = verdicts.get("eac_linux_v2_platform_requirements")
        state = eac.get("state") if isinstance(eac, dict) else None
        trust = verdicts.get("hardware_trust")
        if state != "met" or trust != "physical":
            problems.append(f"--require-met asks for the verdict 'met' on a 'physical' TPM, and the result says "
                            f"{_short(state)} on {_short(trust)}")
    gap = _key_proof_gap(result)
    if gap and (require_met or require_baseline is not None):       # both ask for a physical TPM: for its key, not for any key
        problems.append(f"{'--require-met' if require_met else '--require-baseline'} needs a key that the TPM certified, and {gap}")
    checks = result.get("checks") if isinstance(result.get("checks"), list) else []
    for cid in require_pass:
        found = [c for c in checks if isinstance(c, dict) and c.get("id") == cid]
        if len(found) != 1:
            problems.append(f"{cid} is in the result {len(found)} times, and --require-pass needs it once")
            continue
        status, basis = found[0].get("status"), found[0].get("basis")
        if status != "pass":
            problems.append(f"{cid} is {_short(status)}, not 'pass'")
        elif basis not in TPM_BOUND_BASES:
            problems.append(f"{cid} passed on the basis {_short(basis)}, which the TPM does not bind: the attester's own "
                            "report can add a failure but never prove a pass (D-023, D-128)")
    if min_release is not None:
        problem = _release_floor_problem(checks, min_release)
        if problem:
            problems.append(problem)
    if require_baseline is not None:
        problem = _baseline_problem(result, require_baseline)
        if problem:
            problems.append(problem)
    if require_fixes is not None:
        from .policy import kernelfixes, refusal

        problems += kernelfixes.missing_fixes_problems(checks, require_fixes, TPM_BOUND_BASES, refusal.utc_today())
    return problems


def cmd_verify_result(args) -> int:
    import base64
    import time

    from .agent.agent import AgentError, check_pinned_key
    from .evidence import strict_json_loads
    from .verifier.service import result_lifetime, verify_result_signature

    try:
        # Strict: with a key twice the signature covers the last value and another reader may keep the first (VER-3);
        # nesting too deep is unreadable input, not a traceback (VER-4).
        signed = strict_json_loads(Path(args.file).read_bytes())
        if not isinstance(signed, dict) or not isinstance(signed.get("result"), dict):
            raise ValueError("not a signed attestation result")
        # E-219 review RF-1: an empty expectation (an unset shell variable) was skipped, and the result read as valid
        for flag, value in (("--challenge", args.challenge), ("--expect-ak-name", args.expect_ak_name),
                            ("--expect-ek-pseudonym", args.expect_ek_pseudonym)):
            if value is not None and not value.strip():
                raise ValueError(f"{flag} is empty, so it would check nothing")
        # E-261: a requirement spelled so that no check could ever meet it is the caller's mistake, not a verdict
        require_pass = list(dict.fromkeys(args.require_pass or []))
        for cid in require_pass:
            if not CHECK_ID.fullmatch(cid):
                raise ValueError(f"--require-pass {cid!r:.40} names no check (one id per option, as K-10 or PM-1)")
        if args.require_min_release is not None and _release(args.require_min_release) is None:
            raise ValueError(f"--require-min-release {args.require_min_release!r:.40} is not a release name (as 0.1.9)")
        require_baseline = _baseline_version(args.require_baseline)
        if args.require_fixes is not None and not re.fullmatch(r"0|[1-9][0-9]{0,3}", args.require_fixes):
            raise ValueError(f"--require-fixes {args.require_fixes!r:.40} is not a number of days (as 30)")
        require_fixes = None if args.require_fixes is None else int(args.require_fixes)
        want_challenge = base64.b64encode(bytes.fromhex(args.challenge)).decode() if args.challenge is not None else None
    except (OSError, ValueError) as exc:
        print(f"cannot check {args.file}: {exc}", file=sys.stderr)
        return EXIT_ERROR
    pinned = args.public_key or _pinned_verifier_key()
    try:
        check_pinned_key(pinned)
    except AgentError:                          # a typo is no forged result
        print(f"{'--public-key' if args.public_key else 'VERIFIER_PUBLIC_KEY in /etc/tgos/attestation.conf'} isn't a verifier's key: "
              "it must be 32 bytes in base64, 44 characters that end in =", file=sys.stderr)
        return EXIT_ERROR
    if not pinned:
        # A result can be re-signed by anyone who embeds their own key (review verifier-4/agent-3).
        consistent = verify_result_signature(signed)
        print("UNAUTHENTICATED: no verifier public key pinned (--public-key or VERIFIER_PUBLIC_KEY); the signature is "
              f"only {'consistent with' if consistent else 'NOT EVEN consistent with'} the key embedded in the file.")
        return EXIT_UNAUTHENTICATED
    if not verify_result_signature(signed, pinned):
        print("SIGNATURE INVALID for the pinned verifier key")
        return 1
    r = signed["result"]
    subject = r.get("subject") if isinstance(r.get("subject"), dict) else {}
    problems = []
    # PROTO-2: a missing or invalid expires_at is a failure, never "valid forever" (results of older TGOS verifiers
    # carry none); an expired result fails as before.
    lifetime, lifetime_text = result_lifetime(r, time.time())
    if lifetime == "expired":
        problems.append(f"the result {lifetime_text}")
    elif lifetime != "valid":
        problems.append(f"the result is not current: {lifetime_text}")
    if want_challenge is not None and r.get("relying_party_challenge") != want_challenge:
        problems.append(f"relying-party challenge mismatch (result carries {r.get('relying_party_challenge')!r})")
    for flag, key in (("expect_ak_name", "ak_name"), ("expect_ek_pseudonym", "ek_pseudonym")):
        want = getattr(args, flag)
        if want and str(subject.get(key, "")).lower() != want.strip().lower():
            problems.append(f"subject.{key} is {subject.get(key)!r}, expected {want.strip().lower()!r}")
    problems += _requirement_problems(r, args.require_met, require_pass, args.require_min_release, require_baseline, require_fixes)
    if problems:
        print("signature valid (pinned key) but " + "; ".join(problems) + f"; {_signed_verdict(r)}")
        return 1
    checked = [n for n, v in (("challenge", want_challenge), ("AK name", args.expect_ak_name),
                              ("EK pseudonym", args.expect_ek_pseudonym)) if v]
    required = ((["verdict met on a physical TPM"] if args.require_met else []) + [f"{c} pass" for c in require_pass]
                + ([f"the kernel and initrd of {args.require_min_release} or later (K-10)"] if args.require_min_release else [])
                + ([f"TGOS baseline {require_baseline} met"] if require_baseline is not None else [])
                + ([f"every repair of the kernel and the boot loader that the verifier's lists know and that is older than {require_fixes} days (K-15, SB-5)"]
                   if require_fixes is not None else []))
    # Review RR-1: a check's pass says nothing about the TPM that quoted it (K-10 passes on a software TPM's consistent log)
    verdicts = r.get("verdicts") if isinstance(r.get("verdicts"), dict) else {}
    asked = " and ".join(o for o, on in (("--require-pass", require_pass), ("--require-min-release", args.require_min_release),
                                         ("--require-fixes", require_fixes is not None)) if on)
    tpm_note = (f"; note: hardware_trust is {_short(verdicts.get('hardware_trust'))}, and {asked} {'do' if ' and ' in asked else 'does'} not ask "
                "for the TPM (add --require-met)") if (asked and not args.require_met
                                                       and verdicts.get("hardware_trust") != "physical") else ""
    # Review RA4-5 (fourth audit, D-123): a verifier in 'report' mode marks a pseudonym that the quote's qualifiedSigner
    # did not tie to the AK: the same TPM can have another pseudonym, so a ban list by pseudonym is not complete. False
    # also when the TPM did not certify the AK (D-365): then nothing shows that the AK is in the TPM with this pseudonym.
    unbound = ("; note: subject.ek_pseudonym_bound is false (the verifier could not tie this pseudonym to the AK; the same "
               "TPM can have another pseudonym, or the AK is not shown to be in it)") if subject.get("ek_pseudonym_bound") is False else ""
    gap = _key_proof_gap(r)
    gap = f"; note: {gap}" if gap else ""
    print("signature valid (pinned verifier key)" + (f"; {', '.join(checked)} as expected" if checked else "")
          + (f"; required: {', '.join(required)}" if required else "")
          + f"; {lifetime_text}{unbound}{gap}{tpm_note}; {_signed_verdict(r)}")
    return 0


def cmd_mode(args) -> int:
    from .mode import cli_main

    return cli_main(args)


def cmd_games(args) -> int:
    from .games import cli_main

    return cli_main(args)


def cmd_why(args) -> int:
    from .whygame import cli_main

    return cli_main(args)


def cmd_bootentries(args) -> int:
    from .bootentries import cli_main

    return cli_main(args)


def _print_without_encoding_errors() -> None:
    """Text that stdout's encoding cannot carry is printed as a backslash escape. Without this, one unpaired surrogate in
    a printed field ended the process with UnicodeEncodeError and exit code 1, which means 'not met' (review RV-1). The
    JSON readers refuse such text now; this keeps any other path from turning output into a verdict."""
    try:
        sys.stdout.reconfigure(errors="backslashreplace")
    except (AttributeError, ValueError, OSError):   # a stand-in for stdout that is not a text stream
        pass


def _nothing_more_to_write() -> None:
    """stdout and stderr go to /dev/null when they take nothing more. Python would otherwise try again at its end, print words of its own about it and exit with 120."""
    for stream in filter(None, (sys.stdout, sys.stderr)):
        try:
            stream.flush()
        except (OSError, ValueError):
            os.dup2(os.open(os.devnull, os.O_WRONLY), stream.fileno())


def main(argv: list[str] | None = None) -> int:
    """The program `tgos`: whatever goes wrong ends in one line, and never with the exit code of a verdict (a traceback exits with 1, "not met"). Called with
    `argv`, as by the dashboard's helper, it is the command alone, and an error is raised."""
    if argv is not None:
        return _run(argv)
    # The window that asks for an administrator's password shows the command, every word of it (D-074): so short plain text only, as 49-tgos-ask-first.rules has it, and nothing else happens before this.
    if "PKEXEC_UID" in os.environ and not re.fullmatch(r"[ -%'-;=?-~]{0,400}", " ".join(["/usr/bin/tgos", *sys.argv[1:]])):
        print("tgos: with pkexec the command can only have 400 plain letters, digits and signs, without <, > and &. Use sudo instead of pkexec for it.", file=sys.stderr)
        return EXIT_ERROR
    try:
        try:
            return _run(sys.argv[1:])
        finally:
            if sys.stdout:
                sys.stdout.flush()
    except KeyboardInterrupt:
        code, says = 128 + signal.SIGINT, ""
    except BrokenPipeError:                             # `tgos status | head`: whoever read has seen enough
        code, says = 128 + signal.SIGPIPE, None
    except Exception as exc:  # noqa: BLE001
        why = f"{exc.strerror}{f': {exc.filename}' if exc.filename else ''}" if isinstance(exc, OSError) and exc.strerror else f"{type(exc).__name__}: {exc}".removesuffix(": ")
        code, says = EXIT_ERROR, f"tgos: that didn't work. The reason: {_for_terminal(why)}"
    _nothing_more_to_write()
    if says is not None:
        with contextlib.suppress(OSError, ValueError):  # the disk is full for this line too
            print(says, file=sys.stderr, flush=True)
        _nothing_more_to_write()
    return code


def _run(argv: list[str]) -> int:
    _print_without_encoding_errors()
    p = argparse.ArgumentParser(prog="tgos", description="TGOS platform integrity tooling")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status", help="evaluate this machine from local measurements")
    s.add_argument("--json", action="store_true"); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("attest", help="attest this machine to a verifier",
                       epilog="Exit codes: 0 met, 1 not met, 2 error/refused, 3 met only on a virtual TPM or in a virtual machine, "
                              "5 result not authenticated (no pinned verifier key).")
    s.add_argument("--verifier", required=True); s.add_argument("--json", action="store_true")
    s.add_argument("--verifier-key", help="pin the verifier's Ed25519 public key (base64); default VERIFIER_PUBLIC_KEY in "
                                          "/etc/tgos/attestation.conf. Without a pinned key the result is never authoritative (exit 5)")
    s.add_argument("--challenge", help="relying-party challenge, hex (8-64 bytes), bound into the quote nonce")
    s.add_argument("--allow-insecure-http", action="store_true",
                   help="allow plain http:// to a non-loopback verifier (lab networks only: the EK certificate and event "
                        "log cross the network in clear), or to a loopback one whose socket is not root's (a verifier "
                        "you started as yourself: any local user could listen there instead); default "
                        "ALLOW_INSECURE_HTTP in /etc/tgos/attestation.conf")
    s.set_defaults(fn=cmd_attest)
    s = sub.add_parser("session", help="answer a game server's questions about one player's connection (docs/one-pc-one-player.md)",
                       description="Reads questions, one line of JSON each, from the standard input and writes a line of JSON with the "
                                   "verifier's signed result for each, until the input ends. Meant to be started by a game's own "
                                   "anti-cheat, as root. Saves nothing. Exit codes: 0 the questions ended, 2 error.")
    s.add_argument("--verifier", required=True)
    s.add_argument("--verifier-key", help="as for `tgos attest`")
    s.add_argument("--allow-insecure-http", action="store_true", help="as for `tgos attest`")
    s.set_defaults(fn=cmd_session)
    s = sub.add_parser("verifier", help="run the development verifier")
    s.add_argument("--host", default="127.0.0.1"); s.add_argument("--port", type=int, default=8080)
    s.add_argument("--state", default="/var/lib/tgos-verifier"); s.add_argument("--wellknown")
    s.add_argument("--trust-virtual", action="append", help="PEM root for virtual (lab) TPMs")
    s.add_argument("--trust-virtual-intermediate", action="append")
    s.add_argument("--trust-physical-dir", action="append", help="directory of TPM manufacturer root CAs (e.g. data/tpm-roots/physical)")
    s.add_argument("--physical-intermediates-dir", action="append", help="directory of TPM manufacturer intermediate CAs (e.g. data/tpm-roots/intermediates)")
    s.add_argument("--require-physical", action="store_true")
    s.add_argument("--qualified-signer-check", choices=("enforce", "report"), default="enforce",
                   help="enforce (default): a quote whose qualifiedSigner is not the AK's qualified name under the EK fails")
    s.add_argument("--key-proof-check", choices=("enforce", "report"), default="enforce",
                   help="enforce (default): the TPM itself must certify the attestation key, which also holds on a TPM with the flaw "
                        "CVE-2026-6726; report: accept evidence without this proof, from TGOS before 0.9, and say so in the result")
    s.add_argument("--answer-limit", type=_answer_limit, default=30, metavar="SECONDS",
                   help="seconds from the challenge to the complete answer (default 30, at most 60). A longer limit gives an attack on a "
                        "TPM with the flaw CVE-2026-6727 more time")
    s.add_argument("--max-connections", type=int, default=16,
                   help="concurrent connections served; more are answered 503 at once (default 16)")
    s.add_argument("--max-appraisals", type=int, default=2,
                   help="evidence bodies parsed and appraised at once; others wait up to 60 s, then 503 (default 2)")
    s.add_argument("--max-open-sessions", type=int, default=1024,
                   help="sessions created but not yet used or expired; more are answered 503 (default 1024)")
    s.add_argument("--max-sessions-per-client", type=int,
                   help="open sessions per client address (all of 127.0.0.0/8 counts as one); more are answered 429 "
                        "(default 1/16 of --max-open-sessions, so 64). Behind a reverse proxy every client has the "
                        "proxy's address: set it to --max-open-sessions there")
    s.add_argument("--max-connections-per-client", type=int,
                   help="connections served at once per client address; more wait up to 10 s, then get 429 (default half "
                        "of --max-connections, so 8). Behind a reverse proxy set it to --max-connections")
    s.add_argument("--store-limit", type=_at_least_one, metavar="MiB",
                   help="MiB of evidence and signed results kept in <state>/results/; the oldest go first to make room, "
                        "and an evidence body larger than the limit is not kept (default 1024). The audit log is rotated "
                        "at 64 MiB with 3 old files")
    s.set_defaults(fn=cmd_verifier)
    s = sub.add_parser("verify-result", help="check the signature on a saved attestation result",
                       epilog="Exit codes: 0 valid for the pinned key, within its signed lifetime (and all --challenge/"
                              "--expect-* match and every --require-* holds), 1 invalid, expired, no valid expires_at, "
                              "mismatch, or a requirement not met, 2 unreadable input, 5 no verifier key pinned "
                              "(unauthenticated). Without --require-*, 0 says nothing about the verdict.")
    s.add_argument("file"); s.add_argument("--public-key", help="the verifier's Ed25519 public key (base64) to authenticate against")
    s.add_argument("--challenge", help="the relying-party challenge (hex) the result must carry")
    s.add_argument("--expect-ak-name", help="the AK Name (hex, as in result.subject.ak_name) the result must name")
    s.add_argument("--expect-ek-pseudonym", help="the EK pseudonym (hex, result.subject.ek_pseudonym) the result must name")
    s.add_argument("--require-met", action="store_true",
                   help="the signed verdict must be 'met' with hardware_trust 'physical', and the TPM must have certified the "
                        "key behind the result (a verifier since 0.9; attestation_key.proof 'certified')")
    s.add_argument("--require-pass", action="append", metavar="CHECK",
                   help="this check (for example K-10) must be in the result once, with the status 'pass' on a basis the "
                        "TPM binds (not 'attester-reported'); repeat for more. It does not ask for the TPM: an unchanged "
                        "TGOS release on its protected entry and a physical TPM is --require-met --require-pass PM-1 "
                        "--require-pass K-10")
    s.add_argument("--require-min-release", metavar="VERSION",
                   help="K-10 must have passed, and the kernel and initrd it matched must have been published in TGOS "
                        "release VERSION (as 0.1.9) or a later one, so a PC started from files that only older releases "
                        "shipped is refused (a rollback to a known kernel). Files that an older release shares with "
                        "VERSION pass too. It does not check the deployment (K-11) or ask for the TPM (add --require-met)")
    s.add_argument("--require-baseline", metavar="VERSION",
                   help="the result's TGOS baseline VERSION (as 1) must be 'met', and its signed checks must meet it when "
                        "this program judges them too. Baseline 1 asks for a physical TPM and the protected start of a "
                        "published TGOS release; its criteria never change (D-215)")
    s.add_argument("--require-fixes", metavar="DAYS",
                   help="the kernel (K-15) and GRUB (SB-5) that were started must have every published repair that is older than DAYS (as 30), by the lists of "
                        "the verifier; its list of kernel repairs must not be older than that either. How old its list for GRUB is, no result says. It goes by the kernel's version number, and it does not ask "
                        "for the TPM (add --require-met)")
    s.set_defaults(fn=cmd_verify_result)
    from . import bootentries as _be, mode as _mode  # light modules (no third-party imports)
    s = sub.add_parser("mode", help="show or switch the boot mode (Protected Gaming Mode / General developer mode)")
    _mode.add_arguments(s); s.set_defaults(fn=cmd_mode)
    s = sub.add_parser("bootentries", help="regenerate/show the General (developer) mode GRUB entries")
    _be.add_arguments(s); s.set_defaults(fn=cmd_bootentries)
    from . import games as _games
    s = sub.add_parser("games", help="which of your installed games have a Linux path, and which need Windows (reads the lists of Steam, the Epic Games Launcher, Heroic, Lutris and other launchers)",
                       epilog="Exit codes: 0 a game library was read, or --find found a game on the list, 1 neither, 2 the game list could not be read, or run as root.")
    _games.add_arguments(s); s.set_defaults(fn=cmd_games)
    from . import whygame as _why
    s = sub.add_parser("why", help="why did my game quit? What the anti-cheat wrote, what is known about the game, and this PC's security checks, in plain words",
                       epilog="Exit codes: 0 done, 1 no such game in the logs, 2 wrong use, or run as root.")
    _why.add_arguments(s); s.set_defaults(fn=cmd_why)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
