"""R07: an HONEST protected boot is shown not_met by the boot-time status snapshot while plymouthd is still running.

The real collector (status/collectors.collect_runtime) on a fake root modelled on tests/test_verdict_r4._fake_root's
honest "lock active" root (genuine tgos-dev-protected measured boot), at the moment tgos-status.service takes the boot
snapshot: the boot splash plymouthd (started in the initrd, before the CAP_SYS_RAWIO drop; recorded by the hardening as
in evidence/M5/tgos-dev-protected.txt "467:plymouthd") has not quit yet. PM-2 fails on it (D-008/L4: a live pre-drop
holder fails). packaging/dashboard/tgos-status.service is ordered only After=local-fs.target tpm2.target (WantedBy=
multi-user.target), i.e. not after plymouth-quit(-wait).service, and the dashboard does not auto-refresh a same-boot
snapshot younger than STALE_AFTER_SECONDS (15 min), so the user sees "not met" after an honest boot.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import dv_common as D
from dv_common import P, R, S
from tgos.dashboard import model as dmodel
from tgos.policy.checks import eac_v2_verdict, evaluate
from tgos.status import collectors


def local_status(root: Path):
    collectors.read_pcrs_sysfs = lambda bank="sha256", pcrs=range(24): S.quoted_pcrs(R.VM)
    collectors.MOK_DIR = str(R.VEC / "mok")
    rt = collectors.collect_runtime(root=str(root))
    rt.virtualization, rt.secure_boot_efivar, rt.setup_mode_efivar = "kvm", 1, 0
    for u in rt.protected_enforcement["units"].values():
        u.update(load_state="loaded", active_state="active", sub_state="exited", result="success",
                 unit_file_state="static")
    local = collectors.collect_local_measured_boot(str(R.VEC / "eventlog.bin"), str(R.VEC / "ima.bin"))
    found = evaluate(local.measured, rt, R.WK, local.context)
    return {c.id: c for c in found}, eac_v2_verdict(found)


def add_plymouthd(root: Path, alive: bool):
    if not alive:
        return
    pid = 467
    status = (f"Name:\tplymouthd\nState:\tS (sleeping)\nCapInh:\t0000000000000000\nCapPrm:\t{P.CAPBND_FULL}\n"
              f"CapEff:\t{P.CAPBND_FULL}\nCapBnd:\t{P.CAPBND_FULL}\nCapAmb:\t0000000000000000\n")
    (root / f"proc/{pid}/ns").mkdir(parents=True, exist_ok=True)
    (root / f"proc/{pid}/status").write_text(status)
    (root / f"proc/{pid}/stat").write_text(f"{pid} (plymouthd) S 1 {pid} {pid} 0 -1 4194560 0 0 0 0 0 0 0 0 20 0 1 0 312\n")
    (root / f"proc/{pid}/ns/user").symlink_to("user:[4026531837]")


def main():
    print(f"tgos-status.service ordering: {[l for l in (D.REPO / 'packaging/dashboard/tgos-status.service').read_text().splitlines() if l.startswith(('After=', 'WantedBy=', 'Before='))]}")
    print(f"dashboard STALE_AFTER_SECONDS = {dmodel.STALE_AFTER_SECONDS} (a same-boot snapshot younger than this is shown "
          "as current and not auto-refreshed)")
    for alive in (True, False):
        base = Path(tempfile.mkdtemp(prefix="dv-r07-"))
        root = R._fake_root(base, masked=False)          # honest: lock active, result files of this boot, sysctls in force
        add_plymouthd(root, alive)
        c, v = local_status(root)
        print(f"\nplymouthd {'STILL RUNNING (boot snapshot before plymouth-quit)' if alive else 'exited (after login)'}: "
              f"verdict={v['state']} failing={v['failing']}")
        print(f"  PM-2: {c['PM-2'].status} {c['PM-2'].detail[:420]}")
        print(f"  remediation: {c['PM-2'].remediation[:300]}")
        print(f"  IO-1: {c['IO-1'].status}; K-6: {c['K-6'].status}")


if __name__ == "__main__":
    main()
