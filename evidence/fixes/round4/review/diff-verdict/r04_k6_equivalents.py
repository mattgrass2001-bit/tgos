"""R04: K-6 counts a weakening parameter but not its equivalent spellings / per-component switches.

Each word is appended to the genuine TGOS 0.1.1 protected line (re-measured, real Verifier, honest TGOS 0.1.2 agent).
REFERENCE rows are words K-6 counts today; the rows below each are kernel or systemd switches with the same effect (the
TGOS 0.1.1 kernel carries every parameter name: kfacts_dv.txt; systemd 262 PID 1 options: dracut_systemd_dv.txt).

  noefi                         drivers/firmware/efi/efi.c setup_noefi(): disable_runtime = true - exactly what
                                efi=noruntime does (parse_efi_cmdline), which K-6 counts.
  nopti / pti=off, spectre_v2=off, nospectre_v2, spectre_v2_user=off, mds=off, l1tf=off, retbleed=off,
  spec_store_bypass_disable=off, tsx_async_abort=off, mmio_stale_data=off, gather_data_sampling=off, srbds=off,
  spec_rstack_overflow=off, reg_file_data_sampling=off, spectre_bhi=off, indirect_target_selection=off, tsa=off,
  vmscape=off                   arch/x86/kernel/cpu/bugs.c / mm/pti.c: each switches off ONE of the mitigations that
                                mitigations=off switches off together (K-6 counts mitigations=off: "cross-process data
                                leakage"); nopti on a Meltdown-affected CPU lets any process read kernel memory.
  -- PID 1 argv --               init/main.c unknown_bootoption(): a word with no '.' and no '=' that the kernel does not
                                know is passed to init as an ARGUMENT, and systemd(1) parses its argv with getopt_long():
  --unit <word>                 the initrd's systemd sets its default unit to <word>; a dotless name is invalid, so it
                                logs "Falling back to rescue.target" (string in the image's systemd) = initrd rescue
                                shell; K-6 counts rd.rescue / systemd.unit= but not this.
  --confirm-spawn               systemd.confirm_spawn (counted) as a PID 1 option (initrd).
  --crash-action shell          systemd.crash_action= (counted) as a PID 1 option (initrd).
"""
from __future__ import annotations

import dv_common as D
from dv_common import R, kcmd

CASES = [
    ("REFERENCE counted", "efi=noruntime"),
    ("equivalent", "noefi"),
    ("REFERENCE counted", "mitigations=off"),
    ("equivalent", "nopti"), ("equivalent", "pti=off"), ("equivalent", "spectre_v2=off"),
    ("equivalent", "nospectre_v2"), ("equivalent", "spectre_v2_user=off"), ("equivalent", "mds=off"),
    ("equivalent", "l1tf=off"), ("equivalent", "retbleed=off"), ("equivalent", "spec_store_bypass_disable=off"),
    ("equivalent", "tsx_async_abort=off"), ("equivalent", "mmio_stale_data=off"),
    ("equivalent", "gather_data_sampling=off"), ("equivalent", "srbds=off"), ("equivalent", "spec_rstack_overflow=off"),
    ("equivalent", "reg_file_data_sampling=off"), ("equivalent", "spectre_bhi=off"),
    ("equivalent", "indirect_target_selection=off"), ("equivalent", "tsa=off"), ("equivalent", "vmscape=off"),
    ("equivalent", "nopti nospectre_v1 nospectre_v2 spec_store_bypass_disable=off mds=off l1tf=off retbleed=off "
                   "tsx_async_abort=off mmio_stale_data=off gather_data_sampling=off srbds=off spec_rstack_overflow=off "
                   "reg_file_data_sampling=off spectre_bhi=off indirect_target_selection=off tsa=off vmscape=off"),
    ("REFERENCE counted", "rd.rescue"), ("REFERENCE counted", "rd.systemd.unit=rescue.target"),
    ("PID 1 argv", "--unit x"),
    ("REFERENCE counted", "systemd.confirm_spawn"), ("PID 1 argv", "--confirm-spawn"),
    ("REFERENCE counted", "systemd.crash_action=shell"), ("PID 1 argv", "--crash-action shell"),
]


def main():
    h = D.make_harness()
    print(f"{'kind':18} {'verdict':20} {'K-6':5} {'MB-2':5}  word(s)")
    for kind, extra in CASES:
        res = R.appraise_vector(h, extra, runtime=D.honest_remote_runtime(extra))
        c = {x["id"]: x for x in res["checks"]}
        v = D.verdict_of(res)
        print(f"{kind:18} {v['state']:20} {c['K-6']['status']:5} {c['MB-2']['status']:5}  {extra[:110]}")
    print("\nHow the kernel hands the PID 1 words over (TGOS's own port of parse_args): the words that are not kernel "
          "parameters and have no '.'/'=' go to init's argv (and, being in /proc/cmdline, nowhere else):")
    for extra in ("--unit x", "--confirm-spawn", "--crash-action shell"):
        cmd = kcmd.parse(" ".join(D.PROTECTED_ARGV + extra.split()))
        tail = cmd.params[-len(extra.split()):]
        print(f"  {extra!r}: kernel params {tail}; init_args (after a bare '--') {cmd.init_args}; dashes={cmd.dashes}")


if __name__ == "__main__":
    main()
