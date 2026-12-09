"""Skeptic (round 4, diff-verdict lens): offline counter-checks on the CURRENT tree (/srv/tgos-lab/repo/src).

Same harness as the reviewer (rerun/dv_common.py, a verbatim copy): the genuine tgos-dev-protected vector (real TGOS
0.1.1 protected boot, swtpm, VIRTUAL) with GRUB's linux line edited, both PCR 8 events and the IMA boot_aggregate/PCR 10
recomputed exactly as an honest boot of that line, appraised by the REAL Verifier (SimTPM keys, VIRTUAL anchor).

  R01-cf  Does keeping tgos.mode=protected matter for the sysctl downgrade?  The same four lowered TGOS-K-9 sysctls on
          the protected kargs WITHOUT the marker (what D-008 judges "like any distribution"), and the marker-less line
          with TGOS's values measured but lowered at runtime (without the marker tgos-protected-sysctl does not run, so
          sysctl.d - e.g. Bazzite's yama-ptrace-enable - or root lowers them; the reviewer's live step K).
  R04-x   More PID-1 argv spellings the TGOS image's own systemd 262.1 accepts (sk_r04_systemd_argv.txt): unique
          prefixes (--confirm, --crash-sh, --un) and --service-watchdogs 0 (systemd.service_watchdogs= is counted).
  R04b-x  mitigations= values the TGOS kernel reads as OFF or as all attack vectors off (sk_r04b_mitigations_parse.txt:
          strncmp(arg, "off", 3) - a PREFIX - and the 7.x attack-vector controls), next to the counted mitigations=off.
  R05-x   The junk shapes the engineer's own test_pm2_remote_junk_from_the_attester_never_passes() covers still return
          a result; only the unhashable pid raises.

Run inside tgos-lab:  python3 -B evidence/fixes/round4/skeptic/diff-verdict/sk_offline_checks.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "rerun"))
import dv_common as D                      # noqa: E402
from dv_common import P, R, S              # noqa: E402

MARK = "tgos.mode=protected"
DOWN_ALL = ["sysctl.kernel.yama.ptrace_scope=0", "sysctl.kernel.kptr_restrict=0", "sysctl.kernel.dmesg_restrict=0",
            "sysctl.kernel.perf_event_paranoid=-1"]


def row(res, ids=("K-6", "PM-2", "K-9")):
    v = D.verdict_of(res)
    c = S.by_id(res)
    return (f"verdict={v['state']:20} failing={v['failing']} unverified={v['unverified']} | "
            + " ".join(f"{i}={c[i]['status']}" for i in ids if i in c))


def main():
    h = D.make_harness()
    print(f"src under test: {D.SRC}")

    print("\n=== R01-cf: the four lowered TGOS-K-9 sysctls, with and without the protected marker ===")
    for tag, remove, append in (("protected line + lowered sysctls (reviewer case D)", [], DOWN_ALL),
                                ("same kargs WITHOUT tgos.mode=protected + lowered sysctls", [MARK], DOWN_ALL),
                                ("same kargs WITHOUT the marker, TGOS values measured, running lowered", [MARK], [])):
        tf = D.edit_line(remove=remove, append=append)
        body = D.remeasure_tf(tf)[3]
        if remove:
            rt = D.plain_runtime(body, ptrace_scope=0, kptr_restrict=0, dmesg_restrict=0, perf_event_paranoid=-1,
                                 kexec_load_disabled=1, unprivileged_bpf_disabled=1, randomize_va_space=2)
        else:
            rt = D.honest_remote_runtime(" ".join(append), ptrace_scope=0, kptr_restrict=0, dmesg_restrict=0,
                                         perf_event_paranoid=-1)
        res = D.appraise_tf(h, tf, rt)
        print(f"  {tag:70} {row(res)}")
        k9 = S.by_id(res)["K-9"]["detail"]
        print(f"      K-9: {k9[:150]}")

    print("\n=== R04-x: PID-1 argv spellings on the protected line (honest TGOS 0.1.2 agent) ===")
    for extra in ("systemd.confirm_spawn", "--confirm-spawn", "--confirm", "systemd.crash_shell", "--crash-shell",
                  "--crash-sh", "systemd.unit=rescue.target", "--unit rescue.target", "--un rescue.target",
                  "systemd.service_watchdogs=0", "--service-watchdogs 0", "-s", "single"):
        res = R.appraise_vector(h, extra, runtime=D.honest_remote_runtime(extra))
        print(f"  {extra:30} {row(res, ('K-6', 'PM-2'))}")

    print("\n=== R04-consequence: '--confirm-spawn' used to SKIP tgos-protected-hardening.service ('s' = skip, the job")
    print("    still reports success): what an HONEST agent then reports, and what a LYING agent gets ===")
    extra = "--confirm-spawn"
    ok = D.honest_remote_runtime(extra)
    skipped = P.with_record({"protected_enforcement": ok["protected_enforcement"]}, hardening=None,
                            pid1_capbnd=P.CAPBND_FULL, usermodehelper_bset=P.UMH_FULL)
    rt = dict(ok, protected_enforcement=skipped["protected_enforcement"])
    res = R.appraise_vector(h, extra, runtime=rt)
    print(f"  honest agent (no result file, CapBnd full): {row(res, ('K-6', 'PM-2'))}")
    print(f"      PM-2: {S.by_id(res)['PM-2']['detail'][:230]}")
    res = R.appraise_vector(h, extra, runtime=ok)
    print(f"  lying agent (reports the lock in force):    {row(res, ('K-6', 'PM-2'))}")
    res = R.appraise_vector(h, "", runtime=D.honest_remote_runtime(""))
    print(f"  same lying report after an /etc mask (genuine line, nothing on the measured line): {row(res, ('K-6', 'PM-2'))}")

    print("\n=== R04b-x: mitigations= values (honest agent) ===")
    for extra in ("mitigations=off", "mitigations=OFF", "mitigations=off,no_cross_thread", "mitigations=off,",
                  "mitigations=auto,no_user_kernel,no_user_user,no_guest_host,no_guest_guest,no_cross_thread",
                  "nopti", "noefi"):
        res = R.appraise_vector(h, extra, runtime=D.honest_remote_runtime(extra))
        print(f"  {extra[:88]:88} {row(res, ('K-6',))}")

    print("\n=== R05-x: attester junk in the PM-2 holder records ===")
    for tag, hard, live in (("int pids (control)", [{"pid": 467, "comm": "plymouthd"}],
                             [{"pid": 467, "comm": "plymouthd"}]),
                            ("string pid", [{"pid": "467", "comm": "plymouthd"}], [{"pid": "467", "comm": "x"}]),
                            ("holder record not a dict", ["467"], ["467"]),
                            ("list pid (reviewer)", [{"pid": [467], "comm": "plymouthd"}],
                             [{"pid": 467, "comm": "plymouthd"}]),
                            ("dict pid in live list (reviewer)", [{"pid": 467, "comm": "plymouthd"}],
                             [{"pid": {"x": 1}, "comm": "plymouthd"}])):
        rt = D.honest_remote_runtime("")
        rec = rt["protected_enforcement"]
        rec["hardening"] = P.hardening_file(holders=[{"pid": 467, "comm": "plymouthd"}])
        rec["hardening"]["rawio_holders"] = hard
        rec["rawio_holders"], rec["rawio_holders_total"] = live, 1
        try:
            res = R.appraise_vector(h, "", runtime=rt)
            print(f"  {tag:34} result returned: {row(res, ('PM-2',))}")
        except Exception as exc:  # noqa: BLE001
            print(f"  {tag:34} RAISED {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
